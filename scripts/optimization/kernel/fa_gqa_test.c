// fa_gqa_test.c - standalone numeric + speed check of ggml_fa_gqa_decode_chunk.
// Build on the board: gcc -O3 -mcpu=cortex-a55+crypto+dotprod+noi8mm+nosve -o fa_gqa_test fa_gqa_test.c -lm
#include <arm_neon.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef __fp16 ggml_fp16_t;
#define GGML_CPU_FP16_TO_FP32(x) ((float) (x))
#include "fa_gqa_decode.inc"

// Reference: per-head scalar online softmax, as in ggml one_chunk (F32 math).
static void ref_chunk(const float * q, const ggml_fp16_t * K, const ggml_fp16_t * V,
                      const ggml_fp16_t * mask, float scale, int64_t n, int rep, float * out, int64_t hs) {
    for (int h = 0; h < rep; ++h) {
        float M = -INFINITY, S = 0.0f, acc[64] = {0};
        for (int64_t i = 0; i < n; ++i) {
            float mv = mask ? (float) mask[i] : 0.0f;
            if (mv == -INFINITY) continue;
            float s = 0.0f;
            for (int d = 0; d < 64; ++d) s += (float) K[i*64 + d] * q[h*64 + d];
            s = s*scale + mv;
            float ms = 1.0f, vs = 1.0f;
            if (s > M) { ms = expf(M - s); M = s; for (int d = 0; d < 64; ++d) acc[d] *= ms; }
            else       { vs = expf(s - M); }
            for (int d = 0; d < 64; ++d) acc[d] += (float) V[i*64 + d] * vs;
            S = S*ms + vs;
        }
        float * p = out + h*hs;
        p[0] = M; p[1] = S;
        for (int d = 0; d < 64; ++d) p[2 + d] = acc[d];
    }
}

// Reference structured like ggml: one pass per query head (re-reads K/V per head).
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec*1e-9; }

static float frand(void) { return (float) rand() / RAND_MAX * 2.0f - 1.0f; }

int main(void) {
    const int64_t n = 8192;
    int fails = 0;
    for (int rep = 1; rep <= 4; rep *= 2) {
        ggml_fp16_t * K = malloc(n*64*sizeof *K);
        ggml_fp16_t * V = malloc(n*64*sizeof *V);
        ggml_fp16_t * mk = malloc(n*sizeof *mk);
        float q[8*64];
        for (int64_t i = 0; i < n*64; ++i) { K[i] = (ggml_fp16_t) frand(); V[i] = (ggml_fp16_t) frand(); }
        for (int64_t i = 0; i < n; ++i) mk[i] = (i % 97 == 0) ? (ggml_fp16_t) -INFINITY : (ggml_fp16_t) 0.0f;
        for (int i = 0; i < rep*64; ++i) q[i] = frand()*3.0f;
        const int64_t hs = 66;
        float a[8*66], b[8*66];
        const float scale = 0.125f;
        ref_chunk(q, K, V, mk, scale, n, rep, a, hs);
        ggml_fa_gqa_decode_chunk(q, (const char *) K, 64*sizeof *K, (const char *) V, 64*sizeof *V,
                                 mk, scale, 0, n, rep, b, hs);
        double maxrel = 0;
        for (int h = 0; h < rep; ++h) {
            // compare normalized outputs (VKQ / S) and M
            if (fabsf(a[h*hs] - b[h*hs]) > 1e-3f) { printf("rep=%d h=%d M mismatch %g %g\n", rep, h, a[h*hs], b[h*hs]); fails++; }
            for (int d = 0; d < 64; ++d) {
                double ra = a[h*hs + 2 + d] / a[h*hs + 1], rb = b[h*hs + 2 + d] / b[h*hs + 1];
                double rel = fabs(ra - rb) / (fabs(ra) + 1e-3);
                if (rel > maxrel) maxrel = rel;
            }
        }
        if (maxrel > 1e-3) fails++;

        // speed: per-head reference loop vs grouped kernel (single thread)
        const int iters = 20;
        double t0 = now();
        for (int it = 0; it < iters; ++it) ref_chunk(q, K, V, mk, scale, n, rep, a, hs);
        double t1 = now();
        for (int it = 0; it < iters; ++it)
            ggml_fa_gqa_decode_chunk(q, (const char *) K, 128, (const char *) V, 128, mk, scale, 0, n, rep, b, hs);
        double t2 = now();
        printf("rep=%d maxrel=%.2e ref=%.3f ms grouped=%.3f ms speedup=%.2fx\n",
               rep, maxrel, (t1 - t0)/iters*1e3, (t2 - t1)/iters*1e3, (t1 - t0)/(t2 - t1));
        free(K); free(V); free(mk);
    }
    printf("%s\n", fails ? "FAIL" : "PASS");
    return fails ? 1 : 0;
}
