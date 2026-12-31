// SPDX-License-Identifier: GPL-3.0-or-later
// SGRaster mode 4. Each transfer starts on a byte boundary.
#include <stdint.h>
typedef struct { uint8_t *out; unsigned bits, count; } Writer;

static void put(Writer *w, unsigned value, int n) {
    w->bits = (w->bits << n) | value;
    w->count += n;
    while (w->count >= 8) {
        w->count -= 8;
        *w->out++ = w->bits >> w->count;
    }
}
static int length(unsigned v) { return 32 - __builtin_clz(v); }
static void digits(Writer *w, unsigned v) {
    put(w, v, v ? 2*length(v)-1 : 7);
}
// Worst case 13 bits per sample plus terminator and padding.
int encode(const uint8_t *row, const uint8_t *above, int width, uint8_t *out, int capacity) {
    if (width < 1 || width > 16383 || capacity < 2*width+2) return -1;
    Writer w = {out,0,0};
    for (int x=0; x<width;) {
        int start=x, left=x ? row[x-1] : 0;
        int vertical=above && row[x]==above[x];
        if (vertical || row[x]==left) {
            do { x++; } while (x<width && row[x]==(vertical ? above[x] : left));
            int n=x-start;
            if (n>127) { put(&w,1,4); digits(&w,n>>7); }
            put(&w,1,vertical ? 2 : 3);
            digits(&w,n&127);
        } else {
            static const unsigned code[]={0,13,5,4,15,12,29,57,56};
            int d=(int8_t)(row[x++]-left);
            int n=length(d<0 ? -d : d);
            put(&w,code[n],length(code[n]));
            if (n<8) put(&w,d<0 ? (1<<n)-1+d : d,n);
        }
    }
    put(&w,0,12); // five zero bits, pad and discard incomplete byte
    return w.out-out;
}
