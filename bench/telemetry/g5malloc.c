/* Allocation counter for the golden unit, loaded with LD_PRELOAD.
 *
 *   gcc -O2 -fPIC -shared -o libg5malloc.so g5malloc.c -lpthread
 *   G5_MALLOC_OUT=/path/prefix LD_PRELOAD=libg5malloc.so python3 stack/ddsim_golden.py ...
 *
 * Every call to malloc, calloc, realloc, free and the aligned variants is counted per
 * thread, with the requested bytes and a log2 histogram of sizes. One call in
 * G5_MALLOC_SAMPLE (default 4096, drawn at random so that regular patterns do not alias)
 * is sampled: its time, size and return-address stack (glibc backtrace(), which unwinds
 * with the .eh_frame tables and so needs no frame pointers). Sampling starts with the
 * event loop: the benchmark plugin calls g5malloc_event_loop(1) at the start of the first
 * event (start-up alone makes hundreds of millions of calls). Every second each thread
 * appends its running totals to a time series, so the event loop can be cut out later.
 *
 * At exit it writes <prefix>_<pid>.txt:
 *   P <pid> <sample period>
 *   T <thread index> <kernel thread id>
 *   R <thread> <t ns> <allocs> <bytes requested> <frees> <reallocs>
 *   H <thread> <log2 bucket> <allocs>
 *   S <thread> <t ns> <size> <hex return addresses, innermost first>
 *   M <line of /proc/self/maps>
 * Without G5_MALLOC_OUT the library only forwards the calls.
 */
#define _GNU_SOURCE
#include <execinfo.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>

extern void* __libc_malloc(size_t);
extern void* __libc_calloc(size_t, size_t);
extern void* __libc_realloc(void*, size_t);
extern void __libc_free(void*);
extern void* __libc_memalign(size_t, size_t);

#define MAXDEPTH 64
#define NBUCKET 48

typedef struct {
  int64_t t;
  uint64_t size;
  int depth;
  void* pc[MAXDEPTH];
} Sample;

typedef struct {
  int64_t t;
  uint64_t allocs, bytes, frees, reallocs;
} Row;

typedef struct ThreadRec {
  struct ThreadRec* next;
  int index;
  long tid;
  uint64_t allocs, bytes, frees, reallocs;
  uint64_t hist[NBUCKET];
  uint64_t countdown, rng, check;
  int64_t last_row;
  Sample* samples;
  size_t nsamples, capsamples;
  Row* rows;
  size_t nrows, caprows;
} ThreadRec;

static int g_enabled = 0;
static volatile int g_sampling = 0;
static uint64_t g_period = 4096;
static char g_out[4096];
static pthread_mutex_t g_mtx = PTHREAD_MUTEX_INITIALIZER;
static ThreadRec* g_threads = NULL;
static int g_nthreads = 0;
static __thread ThreadRec* t_rec __attribute__((tls_model("initial-exec")));
static __thread int t_busy __attribute__((tls_model("initial-exec")));

static int64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (int64_t)ts.tv_sec * 1000000000LL + ts.tv_nsec;
}

static uint64_t next_gap(ThreadRec* r) {
  /* xorshift64*, uniform in [1, 2 * period - 1]: mean gap = period */
  r->rng ^= r->rng >> 12;
  r->rng ^= r->rng << 25;
  r->rng ^= r->rng >> 27;
  uint64_t x = r->rng * 2685821657736338717ULL;
  return 1 + x % (2 * g_period - 1);
}

static ThreadRec* rec(void) {
  ThreadRec* r = t_rec;
  if (r) return r;
  r = (ThreadRec*)__libc_calloc(1, sizeof(ThreadRec));
  if (!r) return NULL;
  r->tid = (long)syscall(SYS_gettid);
  r->rng = 0x9E3779B97F4A7C15ULL ^ (uint64_t)r->tid ^ (uint64_t)now_ns();
  r->countdown = next_gap(r);
  r->last_row = now_ns();
  pthread_mutex_lock(&g_mtx);
  r->index = g_nthreads++;
  r->next = g_threads;
  g_threads = r;
  pthread_mutex_unlock(&g_mtx);
  t_rec = r;
  return r;
}

static void add_row(ThreadRec* r, int64_t t) {
  if (r->nrows == r->caprows) {
    size_t cap = r->caprows ? 2 * r->caprows : 1024;
    Row* n = (Row*)__libc_realloc(r->rows, cap * sizeof(Row));
    if (!n) return;
    r->rows = n;
    r->caprows = cap;
  }
  Row* w = &r->rows[r->nrows++];
  w->t = t;
  w->allocs = r->allocs;
  w->bytes = r->bytes;
  w->frees = r->frees;
  w->reallocs = r->reallocs;
  r->last_row = t;
}

static void count_alloc(size_t size) {
  if (!g_enabled || t_busy) return;
  t_busy = 1;
  ThreadRec* r = rec();
  if (r) {
    r->allocs++;
    r->bytes += size;
    int b = size ? 64 - __builtin_clzll((unsigned long long)size) : 0;
    r->hist[b < NBUCKET ? b : NBUCKET - 1]++;
    if (g_sampling && --r->countdown == 0) {
      r->countdown = next_gap(r);
      if (r->nsamples == r->capsamples) {
        size_t cap = r->capsamples ? 2 * r->capsamples : 4096;
        Sample* n = (Sample*)__libc_realloc(r->samples, cap * sizeof(Sample));
        if (n) {
          r->samples = n;
          r->capsamples = cap;
        }
      }
      if (r->nsamples < r->capsamples) {
        Sample* s = &r->samples[r->nsamples++];
        s->t = now_ns();
        s->size = size;
        s->depth = backtrace(s->pc, MAXDEPTH);
      }
    }
    if ((++r->check & 0xffff) == 0) {
      int64_t t = now_ns();
      if (t - r->last_row >= 1000000000LL) add_row(r, t);
    }
  }
  t_busy = 0;
}

static void count_free(void* p) {
  if (!g_enabled || t_busy || !p) return;
  ThreadRec* r = t_rec;
  if (!r) {
    t_busy = 1;
    r = rec();
    t_busy = 0;
  }
  if (r) r->frees++;
}

void* malloc(size_t n) {
  void* p = __libc_malloc(n);
  count_alloc(n);
  return p;
}
void* calloc(size_t a, size_t b) {
  void* p = __libc_calloc(a, b);
  count_alloc(a * b);
  return p;
}
void* realloc(void* q, size_t n) {
  void* p = __libc_realloc(q, n);
  if (g_enabled && !t_busy) {
    if (q == NULL) count_alloc(n);
    else if (t_rec) t_rec->reallocs++;
  }
  return p;
}
void free(void* p) {
  count_free(p);
  __libc_free(p);
}
void* memalign(size_t al, size_t n) {
  void* p = __libc_memalign(al, n);
  count_alloc(n);
  return p;
}
void* aligned_alloc(size_t al, size_t n) {
  void* p = __libc_memalign(al, n);
  count_alloc(n);
  return p;
}
int posix_memalign(void** out, size_t al, size_t n) {
  void* p = __libc_memalign(al, n);
  if (!p) return 12; /* ENOMEM */
  *out = p;
  count_alloc(n);
  return 0;
}
void* valloc(size_t n) {
  void* p = __libc_memalign((size_t)sysconf(_SC_PAGESIZE), n);
  count_alloc(n);
  return p;
}

/* Called by the benchmark plugin (bench/plugin) through dlsym. */
void g5malloc_event_loop(int on) { g_sampling = on; }

__attribute__((constructor)) static void g5_init(void) {
  const char* o = getenv("G5_MALLOC_OUT");
  const char* s = getenv("G5_MALLOC_SAMPLE");
  if (s && atoll(s) > 0) g_period = (uint64_t)atoll(s);
  if (o && *o) {
    snprintf(g_out, sizeof(g_out), "%s_%ld.txt", o, (long)getpid());
    void* warm[4];
    t_busy = 1;
    backtrace(warm, 4); /* loads the unwinder before any hook needs it */
    t_busy = 0;
    g_enabled = 1;
  }
}

__attribute__((destructor)) static void g5_dump(void) {
  if (!g_enabled) return;
  t_busy = 1;
  g_enabled = 0;
  FILE* f = fopen(g_out, "w");
  if (!f) return;
  fprintf(f, "P %ld %llu\n", (long)getpid(), (unsigned long long)g_period);
  int64_t t = now_ns();
  pthread_mutex_lock(&g_mtx);
  for (ThreadRec* r = g_threads; r; r = r->next) {
    add_row(r, t);
    fprintf(f, "T %d %ld\n", r->index, r->tid);
    for (size_t i = 0; i < r->nrows; ++i)
      fprintf(f, "R %d %lld %llu %llu %llu %llu\n", r->index, (long long)r->rows[i].t,
              (unsigned long long)r->rows[i].allocs, (unsigned long long)r->rows[i].bytes,
              (unsigned long long)r->rows[i].frees, (unsigned long long)r->rows[i].reallocs);
    for (int b = 0; b < NBUCKET; ++b)
      if (r->hist[b]) fprintf(f, "H %d %d %llu\n", r->index, b, (unsigned long long)r->hist[b]);
    for (size_t i = 0; i < r->nsamples; ++i) {
      Sample* s = &r->samples[i];
      fprintf(f, "S %d %lld %llu", r->index, (long long)s->t, (unsigned long long)s->size);
      for (int d = 0; d < s->depth; ++d) fprintf(f, " %lx", (unsigned long)(uintptr_t)s->pc[d]);
      fputc('\n', f);
    }
  }
  pthread_mutex_unlock(&g_mtx);
  FILE* m = fopen("/proc/self/maps", "r");
  if (m) {
    char line[8192];
    while (fgets(line, sizeof(line), m)) fprintf(f, "M %s", line);
    fclose(m);
  }
  fclose(f);
}
