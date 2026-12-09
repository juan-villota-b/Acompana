// fa_gqa_decode.inc - GQA-grouped single-token flash-attention chunk (CPU, NEON).
//
// Experiment for llama.cpp 56354d9, inserted into ggml/src/ggml-cpu/ops.cpp just
// before ggml_compute_forward_flash_attn_ext_f16(). Used only by the split-KV
// decode path when:
//   neq1 == 1, neq3 == 1, K and V are F16, DK == DV == 64, no softcap,
//   no alibi (max_bias == 0), no bias/kv_rows, rk2 = neq2/nek2 in [1, 8].
//
// For one KV chunk [ic_start, ic_end) and one KV head g, it processes all rk2
// query heads that share g together: each K row and V row is loaded and
// converted once and reused by every query head of the group. Semantics match
// ggml_compute_forward_flash_attn_ext_f16_one_chunk with write_partials:
// for every query head it writes (M, S, VKQ[DV]) into the partials buffer.
//
// The math per head is the reference online softmax, evaluated in F32:
//   s = (q . k) * scale + mask
//   M' = max(M, s); VKQ = VKQ*exp(M-M') + v*exp(s-M'); S = S*exp(M-M') + exp(s-M')
// Q is kept in F32 (the reference converts it to F16 first); the dot product is
// accumulated in F32 from F16 K, so results differ only by rounding.

#if defined(__ARM_NEON) && defined(__ARM_FP16_FORMAT_IEEE)
#define GGML_FA_GQA_DECODE_AVAILABLE 1

#define FA_GQA_D      64
#define FA_GQA_MAXREP 8

static inline float32x4_t fa_gqa_cvt_lo(float16x8_t h) { return vcvt_f32_f16(vget_low_f16(h)); }
static inline float32x4_t fa_gqa_cvt_hi(float16x8_t h) { return vcvt_f32_f16(vget_high_f16(h)); }

static void ggml_fa_gqa_decode_chunk(
        const float       * q_heads,      // [rep][64] F32 queries of this group
        const char        * k_base,       // K row 0 of this KV head
        size_t              k_stride,     // bytes between consecutive KV positions
        const char        * v_base,       // V row 0 of this KV head
        size_t              v_stride,
        const ggml_fp16_t * mask,         // mask row (may be NULL)
        float               scale,
        int64_t             ic_start,
        int64_t             ic_end,
        int                 rep,
        float             * partials,     // partials for query head (g*rep + 0)
        int64_t             head_stride)  // floats between query heads in partials
{
    float32x4_t acc[FA_GQA_MAXREP][16];   // VKQ accumulators, 64 floats per head
    float       M[FA_GQA_MAXREP];
    float       S[FA_GQA_MAXREP];
    float32x4_t qv[FA_GQA_MAXREP][16];

    for (int h = 0; h < rep; ++h) {
        M[h] = -INFINITY;
        S[h] = 0.0f;
        for (int j = 0; j < 16; ++j) {
            acc[h][j] = vdupq_n_f32(0.0f);
            qv[h][j]  = vld1q_f32(q_heads + h*FA_GQA_D + 4*j);
        }
    }

    for (int64_t ic = ic_start; ic < ic_end; ++ic) {
        const float mv = mask ? GGML_CPU_FP16_TO_FP32(mask[ic]) : 0.0f;
        if (mv == -INFINITY) {
            continue;
        }

        // load + convert K row once: 64 halfs -> 16 x float32x4
        const ggml_fp16_t * kr = (const ggml_fp16_t *) (k_base + ic*k_stride);
        float32x4_t kf[16];
        for (int j = 0; j < 8; ++j) {
            const float16x8_t kh = vld1q_f16((const __fp16 *) (kr + 8*j));
            kf[2*j + 0] = fa_gqa_cvt_lo(kh);
            kf[2*j + 1] = fa_gqa_cvt_hi(kh);
        }

        float vs[FA_GQA_MAXREP];
        float ms[FA_GQA_MAXREP];
        for (int h = 0; h < rep; ++h) {
            float32x4_t d0 = vmulq_f32(kf[0], qv[h][0]);
            float32x4_t d1 = vmulq_f32(kf[1], qv[h][1]);
            float32x4_t d2 = vmulq_f32(kf[2], qv[h][2]);
            float32x4_t d3 = vmulq_f32(kf[3], qv[h][3]);
            for (int j = 4; j < 16; j += 4) {
                d0 = vfmaq_f32(d0, kf[j + 0], qv[h][j + 0]);
                d1 = vfmaq_f32(d1, kf[j + 1], qv[h][j + 1]);
                d2 = vfmaq_f32(d2, kf[j + 2], qv[h][j + 2]);
                d3 = vfmaq_f32(d3, kf[j + 3], qv[h][j + 3]);
            }
            const float s = vaddvq_f32(vaddq_f32(vaddq_f32(d0, d1), vaddq_f32(d2, d3)))*scale + mv;

            if (s > M[h]) {
                ms[h] = expf(M[h] - s);
                vs[h] = 1.0f;
                M[h]  = s;
            } else {
                ms[h] = 1.0f;
                vs[h] = expf(s - M[h]);
            }
            S[h] = S[h]*ms[h] + vs[h];
        }

        // load + convert V row once, then VKQ = VKQ*ms + v*vs for every head
        const ggml_fp16_t * vr = (const ggml_fp16_t *) (v_base + ic*v_stride);
        for (int j = 0; j < 8; ++j) {
            const float16x8_t vh = vld1q_f16((const __fp16 *) (vr + 8*j));
            const float32x4_t vlo = fa_gqa_cvt_lo(vh);
            const float32x4_t vhi = fa_gqa_cvt_hi(vh);
            for (int h = 0; h < rep; ++h) {
                float32x4_t a0 = acc[h][2*j + 0];
                float32x4_t a1 = acc[h][2*j + 1];
                if (ms[h] != 1.0f) {
                    a0 = vmulq_n_f32(a0, ms[h]);
                    a1 = vmulq_n_f32(a1, ms[h]);
                }
                acc[h][2*j + 0] = vfmaq_n_f32(a0, vlo, vs[h]);
                acc[h][2*j + 1] = vfmaq_n_f32(a1, vhi, vs[h]);
            }
        }
    }

    for (int h = 0; h < rep; ++h) {
        float * p = partials + h*head_stride;
        p[0] = M[h];
        p[1] = S[h];
        for (int j = 0; j < 16; ++j) {
            vst1q_f32(p + 2 + 4*j, acc[h][j]);
        }
    }
}

#endif // __ARM_NEON && __ARM_FP16_FORMAT_IEEE
