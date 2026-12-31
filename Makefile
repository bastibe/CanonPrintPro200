src/canonprint/_sg.so: src/canonprint/encode.c
	$(CC) -std=c99 -O3 -Wall -fPIC -shared $< -o $@

.PHONY: desktop
desktop:
	mkdir -p "$(HOME)/.local/share/applications"
	printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=CanonPrint PRO-200' 'Exec="$(CURDIR)/.venv/bin/canonprint" %f' 'Icon=$(CURDIR)/src/canonprint/canonprint.svg' 'Terminal=false' 'Categories=Graphics;Photography;' > "$(HOME)/.local/share/applications/canonprint-pro200.desktop"
