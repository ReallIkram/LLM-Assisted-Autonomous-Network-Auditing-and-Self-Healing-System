
#!/bin/bash

set -e

DNS_FILE=$(mktemp)

trap 'rm -f "$DNS_FILE"' EXIT

printf 'nameserver 1.1.1.1\nnameserver 8.8.8.8\n' > "$DNS_FILE"

unshare --mount --propagation private \
    /bin/bash -c '
        mount --bind "$1" /etc/resolv.conf
        shift
        exec "$@"
    ' bash "$DNS_FILE" "$@"
