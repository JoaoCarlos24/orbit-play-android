/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef SF_PREPARATION_H
#define SF_PREPARATION_H
#include "platform.h"
int sf_preparation_available(void);
#include <stddef.h>
/* All calls are serialized by the HTTP service, and excluded during pairing. */
const char *sf_prepare_review(const struct sf_user *, int restore, char proof[65], int *new_identity, int *recovering);
const char *sf_prepare_commit(const struct sf_user *, int restore, const char *proof);
/* Read-only journal gate: 1 needs recovery, 0 clear, -1 invalid/unreadable. */
int sf_preparation_pending(const struct sf_user *);
int sf_preparation_native_error(void);
int sf_preparation_error_key(void);
int sf_preparation_error_step(void);
/* Platform boundary: fixed typed registry keys and trusted directory handles. */
int sf_registry(int write, int key, int type, void *value, size_t size);
int sf_home_directory(int user_id);
int sf_backup_directory(void);
#endif
