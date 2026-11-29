/* Adapted from Orbit Store. SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef ORBIT_PLAY_INSTALL_H
#define ORBIT_PLAY_INSTALL_H
/* Written only by startup; copy the result before publishing it to the API. */
const char *orbit_play_launcher_last_error(void);
const char *orbit_play_launcher_registration_method(void);
void orbit_play_launcher_record_error(const char *step, int system_error, int platform_error);
int orbit_play_launcher_ensure(int state_fd);
/* Injectable platform operations permit filesystem tests without a console. */
int orbit_play_launcher_ensure_at(int state_fd, const char *user_parent, int (*prepare)(void),
                             int (*register_title)(void));
#endif
