/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once
#include <stddef.h>
/* A game or app installed on the console, which a stream can start in. */
struct sf_game { char id[10]; char platform; char name[128]; };
#define SF_GAMES 300
/* Whether text is a title ID such as PPSA01234. */
int sf_title_id(const char *text);
/* What is installed, read under root ("" on the console, a fixture folder in
 * tests): the title-ID folders of the console's app folders, and those of its
 * app-information folders that hold a name. Returns how many were written. */
int sf_games_scan(const char *root, struct sf_game *out, int cap);
/* The list as the body of GET /v1/games. Returns its length, or -1 if it does not fit. */
int sf_games_json(const struct sf_game *games, int count, char *out, size_t cap);
