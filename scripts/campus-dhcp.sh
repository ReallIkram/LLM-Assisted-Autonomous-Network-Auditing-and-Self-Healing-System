#!/bin/sh

set -e

case "$1" in

    deconfig)
        ip -4 addr flush dev "$interface"
        ip -4 route flush dev "$interface"
        ;;

    bound|renew)

        if ! ip -4 -o addr show dev "$interface" \
            | grep -Fq " $ip/24 "
        then
            ip -4 addr flush dev "$interface"
            ip addr add "$ip/24" dev "$interface"
        fi

        set -- $router

        if [ -n "$1" ]; then
            ip route replace default via "$1" dev "$interface"
        fi

        ;;

esac

exit 0