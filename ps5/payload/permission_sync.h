/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once
/* A profile's Remote Play permission, turned on for one stream through the
 * console's own get and set functions and put back afterwards. For firmware
 * where nothing else is prepared: no process memory, registry or file is used. */
struct permission_io {
 void *ctx;
 int (*guard)(void *);     /* 0 while the reviewed profile is still the one meant */
 int (*get)(void *,int *); /* the console's getter: 0 or 1 through its argument */
 int (*set)(void *,int);
};
struct permission_sync { int before, armed, dirty; };
/* Nothing is written unless the getter proved that it reports the value. On an
 * error the permission is back as it was, or `armed` stays set because putting
 * it back failed. */
int permission_apply(struct permission_sync *,const struct permission_io *);
int permission_restore(struct permission_sync *,const struct permission_io *);
