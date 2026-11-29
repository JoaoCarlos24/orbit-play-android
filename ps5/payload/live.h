/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once
#include "platform.h"
/* Serialized by the server's pairing lock. Only volatile selected-user state
 * is owned here. A failed rollback prevents another acquisition.
 * On 13.60 begin prepares the whole live connection, or returns -ENOTSUP before
 * any write when the layout or console state is not the verified case. On other
 * firmware it only turns the selected user's Remote Play permission on, or
 * returns -ENOTSUP with nothing left changed; callers continue without it. */
int sf_live_begin(const struct sf_user *user);
/* While begun: 1 for the whole 13.60 repair, 2 for the permission alone. Else 0. */
int sf_live_mode(void);
int sf_live_check(void);
int sf_live_end(void);
int sf_live_pending(void);
int sf_live_error(void);
int sf_live_step(void);
