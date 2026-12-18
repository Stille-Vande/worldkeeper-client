FROM mariadb:11.8@sha256:8ae188b3e7aef0a748fdaa35dbb6274e3c5ebbc0b21a33aca97077f8d52143a5
USER root
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
 && (getent group 1000 >/dev/null || groupadd -g 1000 worldkeeperdb) \
 && if getent passwd 1000 >/dev/null; then usermod -l worldkeeperdb "$(getent passwd 1000 | cut -d: -f1)"; else useradd -u 1000 -g 1000 --no-create-home --shell /usr/sbin/nologin worldkeeperdb; fi
RUN mkdir -p /var/lib/mysql /run/mysqld /var/lib/mysql-files \
 && chown -R 1000:1000 /var/lib/mysql /run/mysqld /var/lib/mysql-files \
 && chmod 700 /var/lib/mysql /run/mysqld /var/lib/mysql-files \
 && rm -f /usr/local/bin/gosu
USER 1000:1000
CMD ["mariadbd","--user=worldkeeperdb"]
