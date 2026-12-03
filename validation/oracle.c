/* Run the pinned author implementation on exactly the supplied input token IDs. */
#if defined(__MINGW32__)
#include <unistd.h>
#endif
#define TESTING
#include "upstream/run.c"

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    Transformer t;
    build_transformer(&t, argv[1]);
    int p, n;
    while (scanf("%d%d", &p, &n) == 2) {
        if (p < 1 || n < 1 || p + n - 1 > t.config.seq_len) return 3;
        float *logits = NULL;
        for (int i = 0; i < p; ++i) {
            int id;
            if (scanf("%d", &id) != 1 || id < 0 || id >= t.config.vocab_size) return 4;
            logits = forward(&t, id, i);
        }
        for (int k = 0; k < n; ++k) {
            int next = sample_argmax(logits, t.config.vocab_size);
            printf("%s%d", k ? " " : "", next);
            if (k + 1 < n) logits = forward(&t, next, p + k);
        }
        putchar('\n');
    }
    free_transformer(&t);
    return 0;
}

