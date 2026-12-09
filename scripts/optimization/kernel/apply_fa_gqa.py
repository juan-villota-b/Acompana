#!/usr/bin/env python3
"""Apply the GQA-grouped decode flash-attention experiment to a COPY of ops.cpp.

Usage: apply_fa_gqa.py <path/to/ops.cpp> <path/to/fa_gqa_decode.inc>

Refuses to touch a file under the production tree (~/llama.cpp). Exact-anchor
replacement: fails loudly if the expected source text is not found once.
"""
import os
import sys

ops_path, inc_path = sys.argv[1], sys.argv[2]
real = os.path.realpath(ops_path)
if real.startswith(os.path.realpath(os.path.expanduser("~/llama.cpp")) + os.sep):
    sys.exit("refusing to patch the production tree")

src = open(ops_path, encoding="utf-8").read()
inc = open(inc_path, encoding="utf-8").read()

anchor_fn = "static void ggml_compute_forward_flash_attn_ext_f16(\n"
old_loop = """        if (ic_start < nek1) {
            for (int64_t q_head = 0; q_head < neq2; q_head++) {
                ggml_compute_forward_flash_attn_ext_f16_one_chunk(
                    params, dst, q_head, q_head + 1, ic_start, ic_end,
                    chunk_partials, partial_stride);
            }
        } else {"""

new_loop = """        if (ic_start < nek1) {
#if defined(GGML_FA_GQA_DECODE_AVAILABLE)
            static const bool fa_gqa_off = getenv("GGML_FA_GQA_DISABLE") != nullptr;
            float fa_scale = 1.0f, fa_max_bias = 0.0f, fa_softcap = 0.0f;
            memcpy(&fa_scale,    (const float *) dst->op_params + 0, sizeof(float));
            memcpy(&fa_max_bias, (const float *) dst->op_params + 1, sizeof(float));
            memcpy(&fa_softcap,  (const float *) dst->op_params + 2, sizeof(float));
            const ggml_tensor * fa_mask  = dst->src[3];
            const ggml_tensor * fa_sinks = dst->src[4];
            const int64_t fa_rep = (nek2 > 0) ? neq2/nek2 : 0;
            const bool fa_gqa_ok = !fa_gqa_off &&
                k->type == GGML_TYPE_F16 && v->type == GGML_TYPE_F16 &&
                DK == FA_GQA_D && DV == FA_GQA_D &&
                fa_rep >= 1 && fa_rep <= FA_GQA_MAXREP && neq2 == fa_rep*nek2 &&
                nev2 == nek2 && neq3 == 1 && nek3 == 1 && nev3 == 1 &&
                fa_max_bias == 0.0f && fa_softcap == 0.0f && fa_sinks == nullptr &&
                dst->src[6] == nullptr && dst->src[7] == nullptr &&
                (fa_mask == nullptr || (fa_mask->type == GGML_TYPE_F16 && fa_mask->ne[2] == 1 && fa_mask->ne[3] == 1));
            if (fa_gqa_ok) {
                const ggml_fp16_t * mrow = fa_mask ? (const ggml_fp16_t *) fa_mask->data : nullptr;
                float qbuf[FA_GQA_MAXREP*FA_GQA_D];
                for (int64_t g = 0; g < nek2; ++g) {
                    for (int64_t r = 0; r < fa_rep; ++r) {
                        const int64_t iq2 = g*fa_rep + r;
                        memcpy(qbuf + r*FA_GQA_D, (const char *) q->data + iq2*nbq2, FA_GQA_D*sizeof(float));
                    }
                    ggml_fa_gqa_decode_chunk(qbuf,
                        (const char *) k->data + g*nbk2, nbk1,
                        (const char *) v->data + g*nbv2, nbv1,
                        mrow, fa_scale, ic_start, ic_end, (int) fa_rep,
                        chunk_partials + (g*fa_rep)*partial_stride, partial_stride);
                }
            } else
#endif
            for (int64_t q_head = 0; q_head < neq2; q_head++) {
                ggml_compute_forward_flash_attn_ext_f16_one_chunk(
                    params, dst, q_head, q_head + 1, ic_start, ic_end,
                    chunk_partials, partial_stride);
            }
        } else {"""

if src.count(anchor_fn) != 1:
    sys.exit("anchor function not found exactly once")
if src.count(old_loop) != 1:
    sys.exit("split-KV loop not found exactly once")
if "GGML_FA_GQA_DECODE_AVAILABLE" in src:
    sys.exit("already patched")

src = src.replace(anchor_fn, inc + "\n" + anchor_fn, 1)
src = src.replace(old_loop, new_loop, 1)
open(ops_path, "w", encoding="utf-8").write(src)
print("patched", ops_path)
