/*
 * membench.c - minimal, auditable memory bandwidth benchmark for Pass 1.
 *
 * Purpose: measure sustained sequential-read and triad bandwidth on the
 * Orange Pi 4A CPU complex, independent of llama.cpp. Kept intentionally
 * small so the whole measurement path can be reviewed.
 *
 * Working-set semantics (important, and repeated in the summary):
 *   --size-mib N is the TOTAL working-set footprint.
 *     read : one array of N MiB.
 *     triad: three arrays of N/3 MiB each (a = b + q*c), same total.
 *   This keeps the triad footprint inside the 2.6 GiB service limit.
 *
 * Measurement protocol:
 *   1. allocate + touch all pages, one untimed warm-up pass
 *   2. calibrate one timed pass, derive a fixed pass count so that every
 *      repetition lasts at least --min-rep-ms
 *   3. run --reps repetitions with that exact pass count
 *   Bytes moved per pass: read = chunk bytes, triad = 3 * chunk bytes.
 *   Bandwidth = bytes moved / wall time (1e9 bytes = 1 GB).
 *
 * stdout: JSONL, one object per repetition plus one summary object.
 * stderr: human-readable lines.
 *
 * Exit codes: 0 ok, 2 usage error, 3 allocation failure, 4 run failure.
 */

#define _GNU_SOURCE
#include <errno.h>
#include <math.h>
#include <pthread.h>
#include <sched.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

enum mbmode {
    MB_READ = 0,
    MB_TRIAD = 1
};

typedef struct {
    int         id;
    int         nthreads;
    int         mode;
    size_t      off;      /* element offset inside each stream */
    size_t      count;    /* elements per stream for this thread */
    double     *a;
    double     *b;
    double     *c;
    double      q;
    long long   passes;
    double      sum;
} worker_t;

static atomic_int g_go;
static atomic_int g_ready;
static atomic_int g_abort;

static double now_sec(void)
{
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts) != 0) {
        return -1.0;
    }
    return (double) ts.tv_sec + (double) ts.tv_nsec * 1e-9;
}

static int cmp_double(const void *x, const void *y)
{
    double a = *(const double *) x;
    double b = *(const double *) y;
    return (a > b) - (a < b);
}

static double median_of(double *v, int n)
{
    double tmp[64];
    int i;
    if (n <= 0) {
        return 0.0;
    }
    if (n > 64) {
        n = 64;
    }
    for (i = 0; i < n; i++) {
        tmp[i] = v[i];
    }
    qsort(tmp, (size_t) n, sizeof(double), cmp_double);
    if (n % 2) {
        return tmp[n / 2];
    }
    return 0.5 * (tmp[n / 2 - 1] + tmp[n / 2]);
}

static double mean_of(const double *v, int n)
{
    double s = 0.0;
    int i;
    if (n <= 0) {
        return 0.0;
    }
    for (i = 0; i < n; i++) {
        s += v[i];
    }
    return s / (double) n;
}

static void *worker(void *arg)
{
    worker_t *w = (worker_t *) arg;
    const int nthreads = w->nthreads;
    const long long passes = w->passes;
    const size_t n = w->count;
    const size_t off = w->off;
    double *a = w->a + off;
    double *b = (w->b != NULL) ? w->b + off : NULL;
    double *c = (w->c != NULL) ? w->c + off : NULL;
    const double q = w->q;
    double local = 0.0;
    long long p;
    size_t i;

    atomic_fetch_add_explicit(&g_ready, 1, memory_order_acq_rel);
    while (atomic_load_explicit(&g_go, memory_order_acquire) == 0) {
        sched_yield();
    }
    (void) nthreads;

    for (p = 0; p < passes; p++) {
        if (atomic_load_explicit(&g_abort, memory_order_relaxed) != 0) {
            break;
        }
        if (w->mode == MB_READ) {
            /* four independent accumulators: one FP dependency chain would be
             * compute-bound long before the memory system saturates. */
            double s0 = local, s1 = 0.0, s2 = 0.0, s3 = 0.0;
            size_t k = 0;
            const size_t n4 = n & ~(size_t) 3;
            for (; k < n4; k += 4) {
                s0 += a[k];
                s1 += a[k + 1];
                s2 += a[k + 2];
                s3 += a[k + 3];
            }
            for (; k < n; k++) {
                s0 += a[k];
            }
            local = s0 + s1 + s2 + s3;
        } else {
            for (i = 0; i < n; i++) {
                a[i] = b[i] + q * c[i];
            }
        }
    }

    w->sum = local;
    return NULL;
}

/* Run `passes` full passes on `nthreads` threads; returns 0 on success. */
static int run_pass(int mode, int nthreads, size_t *offs, size_t *counts,
                    double *a, double *b, double *c, double q,
                    long long passes, double *elapsed_out, double *bytes_out,
                    double *sum_out)
{
    pthread_t *tids = NULL;
    worker_t  *ws = NULL;
    double t0, t1;
    double bytes = 0.0, sum = 0.0;
    int i;
    int rc = 0;

    tids = calloc((size_t) nthreads, sizeof(*tids));
    ws   = calloc((size_t) nthreads, sizeof(*ws));
    if (tids == NULL || ws == NULL) {
        free(tids);
        free(ws);
        return 4;
    }

    atomic_store_explicit(&g_go, 0, memory_order_release);
    atomic_store_explicit(&g_ready, 0, memory_order_release);
    atomic_store_explicit(&g_abort, 0, memory_order_release);

    {
        int created = 0;
        for (i = 0; i < nthreads; i++) {
            ws[i].id       = i;
            ws[i].nthreads = nthreads;
            ws[i].mode     = mode;
            ws[i].off      = offs[i];
            ws[i].count    = counts[i];
            ws[i].a        = a;
            ws[i].b        = b;
            ws[i].c        = c;
            ws[i].q        = q;
            ws[i].passes   = passes;
            ws[i].sum      = 0.0;
            if (pthread_create(&tids[i], NULL, worker, &ws[i]) != 0) {
                fprintf(stderr, "membench: pthread_create failed\n");
                rc = 4;
                break;
            }
            created++;
        }

        if (rc != 0) {
            /* Release the threads that did start, tell them to stop, and join
             * them before freeing tids/ws. Nothing may outlive this frame. */
            atomic_store_explicit(&g_abort, 1, memory_order_release);
            atomic_store_explicit(&g_go, 1, memory_order_release);
            for (i = 0; i < created; i++) {
                pthread_join(tids[i], NULL);
            }
            free(tids);
            free(ws);
            return 4;
        }
    }

    while (atomic_load_explicit(&g_ready, memory_order_acquire) < nthreads) {
        sched_yield();
    }
    t0 = now_sec();
    atomic_store_explicit(&g_go, 1, memory_order_release);
    for (i = 0; i < nthreads; i++) {
        pthread_join(tids[i], NULL);
    }
    t1 = now_sec();
    *elapsed_out = t1 - t0;

    for (i = 0; i < nthreads; i++) {
        const double chunk = (double) counts[i] * (double) sizeof(double);
        bytes += chunk * (double) passes * ((mode == MB_TRIAD) ? 3.0 : 1.0);
        sum += ws[i].sum;
    }
    *bytes_out = bytes;
    *sum_out = sum;

    free(tids);
    free(ws);
    return rc;
}

static void usage(void)
{
    fprintf(stderr,
            "usage: membench --mode read|triad --size-mib N --threads T\n"
            "                [--reps R] [--min-rep-ms MS] [--label TEXT]\n"
            "  --size-mib N   total working-set footprint in MiB (read: 1 array,\n"
            "                 triad: 3 arrays of N/3 each)\n"
            "  --threads T    worker threads (1..64)\n"
            "  --reps R       timed repetitions (default 5)\n"
            "  --min-rep-ms   minimum duration of one repetition (default 300)\n");
}

int main(int argc, char **argv)
{
    int mode = -1;
    int threads = 0;
    int reps = 5;
    int min_rep_ms = 300;
    long size_mib = 0;
    const char *label = "";
    const char *mode_name = NULL;
    size_t total_bytes = 0;
    size_t n_elems = 0;
    size_t *offs = NULL;
    size_t *counts = NULL;
    double *a = NULL, *b = NULL, *c = NULL;
    double elapsed = 0.0, bytes = 0.0, sum = 0.0;
    double pass_sec = 0.0;
    double gbps[64];
    long long passes = 0;
    int i, rep;
    int rc = 0;
    const double q = 1.5;

    for (i = 1; i < argc; i++) {
        const char *arg = argv[i];
        if (strcmp(arg, "--mode") == 0 && i + 1 < argc) {
            const char *v = argv[++i];
            if (strcmp(v, "read") == 0) {
                mode = MB_READ;
                mode_name = "read";
            } else if (strcmp(v, "triad") == 0) {
                mode = MB_TRIAD;
                mode_name = "triad";
            } else {
                fprintf(stderr, "membench: bad --mode '%s'\n", v);
                return 2;
            }
        } else if (strcmp(arg, "--size-mib") == 0 && i + 1 < argc) {
            size_mib = strtol(argv[++i], NULL, 10);
        } else if (strcmp(arg, "--threads") == 0 && i + 1 < argc) {
            threads = (int) strtol(argv[++i], NULL, 10);
        } else if (strcmp(arg, "--reps") == 0 && i + 1 < argc) {
            reps = (int) strtol(argv[++i], NULL, 10);
        } else if (strcmp(arg, "--min-rep-ms") == 0 && i + 1 < argc) {
            min_rep_ms = (int) strtol(argv[++i], NULL, 10);
        } else if (strcmp(arg, "--label") == 0 && i + 1 < argc) {
            label = argv[++i];
        } else if (strcmp(arg, "--help") == 0 || strcmp(arg, "-h") == 0) {
            usage();
            return 0;
        } else {
            fprintf(stderr, "membench: unknown argument '%s'\n", arg);
            usage();
            return 2;
        }
    }

    if (mode < 0 || size_mib <= 0 || size_mib > 2048 || threads <= 0 || threads > 64 ||
        reps <= 0 || reps > 64 || min_rep_ms < 10 || min_rep_ms > 60000) {
        fprintf(stderr, "membench: invalid or missing arguments\n");
        usage();
        return 2;
    }

    total_bytes = (size_t) size_mib * 1024u * 1024u;
    if (mode == MB_READ) {
        n_elems = total_bytes / sizeof(double);
    } else {
        /* three equal streams, each aligned down to a 64-byte boundary */
        size_t per = (total_bytes / 3u) / 64u * 64u;
        n_elems = per / sizeof(double);
    }
    if (n_elems < (size_t) threads * 8u) {
        fprintf(stderr, "membench: working set too small for %d threads\n", threads);
        return 2;
    }

    {
        size_t alloc_bytes = n_elems * sizeof(double) * ((mode == MB_TRIAD) ? 3u : 1u);
        if (posix_memalign((void **) &a, 64u, alloc_bytes) != 0) {
            a = NULL;
        }
    }
    if (a == NULL) {
        fprintf(stderr, "membench: allocation failed (%zu bytes)\n",
                n_elems * sizeof(double) * ((mode == MB_TRIAD) ? 3u : 1u));
        return 3;
    }
    if (mode == MB_TRIAD) {
        b = a + n_elems;
        c = a + 2u * n_elems;
    }

    /* touch every page and give the streams distinct, non-trivial content */
    {
        size_t k;
        for (k = 0; k < n_elems; k++) {
            a[k] = 1.0 + (double) (k % 7u) * 0.001;
            if (mode == MB_TRIAD) {
                b[k] = 1.0 + (double) (k % 17u) * 0.001;
                c[k] = 0.5 + (double) (k % 13u) * 0.002;
            }
        }
    }

    offs   = calloc((size_t) threads, sizeof(*offs));
    counts = calloc((size_t) threads, sizeof(*counts));
    if (offs == NULL || counts == NULL) {
        fprintf(stderr, "membench: allocation failed\n");
        free(a);
        free(offs);
        free(counts);
        return 3;
    }
    {
        size_t per_thread = (n_elems / (size_t) threads) / 8u * 8u;
        size_t cursor = 0;
        for (i = 0; i < threads; i++) {
            offs[i] = cursor;
            counts[i] = (i == threads - 1) ? (n_elems - cursor) : per_thread;
            cursor += counts[i];
        }
    }

    fprintf(stderr, "membench: mode=%s size_mib=%ld threads=%d reps=%d min_rep_ms=%d\n",
            mode_name, size_mib, threads, reps, min_rep_ms);

    /* warm-up + calibration (one pass, untimed from the caller's view) */
    if (run_pass(mode, threads, offs, counts, a, b, c, q, 1, &pass_sec, &bytes, &sum) != 0) {
        rc = 4;
        goto out;
    }
    if (pass_sec <= 0.0) {
        fprintf(stderr, "membench: calibration produced no time\n");
        rc = 4;
        goto out;
    }
    /* re-calibrate once with a longer pass sequence to damp startup noise */
    {
        double cal = 0.0;
        long long cal_passes = 2;
        if (run_pass(mode, threads, offs, counts, a, b, c, q, cal_passes,
                     &cal, &bytes, &sum) != 0) {
            rc = 4;
            goto out;
        }
        if (cal > 0.0) {
            pass_sec = cal / (double) cal_passes;
        }
    }
    passes = (long long) ceil((double) min_rep_ms / 1000.0 / pass_sec);
    if (passes < 3) {
        passes = 3;
    }
    if (passes > 4096) {
        passes = 4096;
    }
    fprintf(stderr, "membench: calibrated %.3f ms/pass -> %lld passes/rep\n",
            pass_sec * 1000.0, passes);

    for (rep = 0; rep < reps; rep++) {
        double gb;
        if (run_pass(mode, threads, offs, counts, a, b, c, q, passes,
                     &elapsed, &bytes, &sum) != 0) {
            rc = 4;
            goto out;
        }
        if (elapsed <= 0.0) {
            fprintf(stderr, "membench: zero elapsed time\n");
            rc = 4;
            goto out;
        }
        gb = bytes / elapsed / 1e9;
        gbps[rep] = gb;
        printf("{\"bench\": \"membench\", \"label\": \"%s\", \"mode\": \"%s\", "
               "\"size_mib\": %ld, \"total_bytes\": %zu, \"threads\": %d, "
               "\"rep\": %d, \"passes\": %lld, \"bytes_moved\": %.0f, "
               "\"seconds\": %.6f, \"gbps\": %.6f, \"checksum\": %.9e}\n",
               label, mode_name, size_mib, total_bytes, threads, rep + 1, passes,
               bytes, elapsed, gb, sum);
        fflush(stdout);
        fprintf(stderr, "membench: rep %d/%d %.3f s %.2f GB/s\n",
                rep + 1, reps, elapsed, gb);
    }

    {
        double best = gbps[0], worst = gbps[0], med, mean;
        for (i = 1; i < reps; i++) {
            if (gbps[i] > best)  best = gbps[i];
            if (gbps[i] < worst) worst = gbps[i];
        }
        med  = median_of(gbps, reps);
        mean = mean_of(gbps, reps);
        printf("{\"bench\": \"membench_summary\", \"label\": \"%s\", \"mode\": \"%s\", "
               "\"size_mib\": %ld, \"total_bytes\": %zu, \"threads\": %d, "
               "\"reps\": %d, \"passes\": %lld, \"gbps_best\": %.6f, "
               "\"gbps_median\": %.6f, \"gbps_mean\": %.6f, \"gbps_worst\": %.6f, "
               "\"checksum\": %.9e}\n",
               label, mode_name, size_mib, total_bytes, threads, reps, passes,
               best, med, mean, worst, sum);
        fflush(stdout);
        fprintf(stderr, "membench: SUMMARY mode=%s size_mib=%ld threads=%d "
                        "median=%.2f best=%.2f GB/s\n",
                mode_name, size_mib, threads, med, best);
    }

out:
    free(offs);
    free(counts);
    free(a);
    return rc;
}
