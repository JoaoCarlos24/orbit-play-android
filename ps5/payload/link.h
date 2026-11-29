/* SPDX-License-Identifier: GPL-3.0-or-later */
/* Orbit Link inside the helper: the engine is Rust (link/crates/link-ps5) and
 * runs on its own threads. SF_TEST builds use link_mock.c instead. */
#ifndef ORBIT_PLAY_LINK_H
#define ORBIT_PLAY_LINK_H
#include <stddef.h>
/* Starts Orbit Link with its files in data_dir; 0 once running. */
int orbit_link_start(const char *data_dir);
/* Runs an action with name/value pairs; returns JSON for orbit_link_free, or NULL before start. */
char *orbit_link_call(const char *action, const char *const *fields, size_t pairs);
void orbit_link_free(char *answer);
/* 1 if a loopback connection from port was made by Orbit Link for another device. */
int orbit_link_is_tunnel(unsigned short port);
/* Supplied by the helper: console notifications from Orbit Link. */
void orbit_link_notify(const char *message);
#endif
