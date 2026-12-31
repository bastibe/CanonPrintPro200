src/canonprint/_sg.so: src/canonprint/encode.c
	$(CC) -std=c99 -O3 -Wall -fPIC -shared $< -o $@
