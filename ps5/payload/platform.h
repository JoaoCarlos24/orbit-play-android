#ifndef ORBIT_PLAY_PLATFORM_H
#define ORBIT_PLAY_PLATFORM_H
#include <stdint.h>
struct sf_user { int id, slot, enabled; uint64_t account; char name[65]; };
/* The PS5's foreground user. */
int sf_user(struct sf_user *user);
/* The user with this id while they stay logged in, in the foreground or not. */
int sf_logged_in_user(int id, struct sf_user *user);
int sf_pair_init(void);
int sf_pair_generate(uint32_t *pin);
int sf_pair_confirm(int *state, int *error);
void sf_pair_cancel(void);
void sf_notify(const char *text);
int sf_name_process(void);
void sf_install_launcher(void);
int sf_local_address(char address[16]);
/* System software version as "major.minor", for example "13.60". */
void sf_firmware(char version[8]);
/* Folder for Orbit Link's network setup and log. */
void sf_link_directory(char path[256]);
/* Where the console's app folders are read from: "" on the PS5. */
const char *sf_games_root(void);
/* Starts an installed game or app for this user. 0, or the console's error. */
int sf_game_launch(const char *title, int user);
/* Asks the PS5 to turn itself off. 0 once it has accepted. */
int sf_power_off(void);
/* The console's system language as a tag such as "de" or "pt-BR"; "en" when unknown. */
const char *sf_language(void);
#endif
