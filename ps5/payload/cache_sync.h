/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once
#include <stddef.h>
#include <stdint.h>
struct cache_io {
 void *ctx;
 int (*guard)(void *);
 int (*read)(void *,size_t,void *,size_t);
 int (*write)(void *,size_t,const void *,size_t);
};
struct cache_sync {
 unsigned char before[25], after[25];
 int armed, applied, restoring, rollback_error;
};
int cache_apply(struct cache_sync *,const struct cache_io *,uint64_t account);
int cache_restore(struct cache_sync *,const struct cache_io *);
