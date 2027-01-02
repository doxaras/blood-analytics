The first release: a columnar analytics database written from scratch in Blood, with product analytics, an HTTP server, a SQL subset and a live
terminal dashboard. It is a showcase, not a product.

Try it, with made-up events (`q` quits, nothing is kept):

```sh
curl -fL https://github.com/doxaras/blood-analytics/releases/latest/download/blood-analytics-$(uname -s)-$(uname -m).tar.gz | tar xz
blood-analytics-*/demo
```

or `docker run -it --rm ghcr.io/doxaras/blood-analytics demo`.

- Linux x86_64: glibc 2.34 or newer and a processor with AVX2. Linux arm64: glibc 2.34 or newer and a processor like Graviton2, Raspberry Pi 5 or newer.
  macOS: 15 or newer on Apple silicon.
- The macOS programs are not signed or notarised by Apple. `README.txt` in the archive says what to do if macOS refuses to run them.
- `SHA256SUMS` has the checksums.
- The published measurements are of builds for the processor they ran on. These downloads are built for a range of processors.
