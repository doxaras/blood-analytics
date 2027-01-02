blood-analytics: a columnar analytics database written in Blood
https://github.com/doxaras/blood-analytics

A showcase, not a product. Keep your own copy of anything that matters.

See it work, with made-up events (q quits, nothing is kept):

  ./demo

Your own database, in the folder "events":

  ./engine create events                 (or with properties: ./engine create events platform version)
  ./server serve events 8123             (only programs on this machine may ask; ctrl-C stops it)
  ./dash 8123                            (in a second terminal)
  ./engine story example 100000 90       (or a folder with 100,000 made-up users over 90 days)
  ./engine analytics example "funnel view>cart>checkout>purchase within=1d"

How to insert and ask over HTTP, access keys, backups and deletion: see the page above.

Needs
  Linux x86_64   glibc 2.34 or newer (Ubuntu 22.04, Debian 12, RHEL 9), and a processor with AVX2
  Linux aarch64  glibc 2.34 or newer, and a processor like Graviton2 or Raspberry Pi 5, or newer
  macOS arm64    macOS 15 or newer

The macOS programs are not signed or notarised by Apple. If you downloaded the archive with a browser, macOS refuses to run them;
having checked the checksum, allow them with:  xattr -dr com.apple.quarantine .
