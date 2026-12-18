FROM alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e
RUN apk upgrade --no-cache && apk add --no-cache nginx nginx-mod-stream openssl \
 && mkdir -p /var/lib/nginx/logs && ln -sf /dev/stderr /var/lib/nginx/logs/error.log
USER 1000:1000
ENTRYPOINT ["nginx","-c","/edge/nginx.conf","-g","daemon off;"]
