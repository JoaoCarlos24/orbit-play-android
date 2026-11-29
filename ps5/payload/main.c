/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "platform.h"
#include "version.h"
#include "preparation.h"
#include "live.h"
#include "link.h"
#include "games.h"
#include "web.h"
#include <arpa/inet.h>
#include <ctype.h>
#include <errno.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <sys/socket.h>
#include <time.h>
#include <sys/stat.h>
#include <unistd.h>

/* Pages and notifications in the PS5's language. The tables come from ../i18n (web.h): the
 * English text is the key, and a phrase without a translation stays English. Pages follow the
 * browser's Accept-Language; notifications follow the system language. */
static int notify_lang;
static const char *translate(int lang, const char *english) {
    if (lang <= 0 || lang >= SF_LANGUAGES) return english;
    for (int i = 0; i < SF_PHRASES; i++)
        if (!strcmp(sf_phrases[i], english)) return sf_phrase_table[lang][i] ? sf_phrase_table[lang][i] : english;
    return english;
}
#define T(text) translate(lang, text)
/* A phrase with its one {name} filled in. */
static void fill(char *out, size_t cap, const char *phrase, const char *name, const char *value) {
    const char *at = strstr(phrase, name);
    if (!at) { snprintf(out, cap, "%s", phrase); return; }
    snprintf(out, cap, "%.*s%s%s", (int)(at - phrase), phrase, value, at + strlen(name));
}
/* The catalogue for a language tag such as de-AT, or for the first entry of an
 * Accept-Language list: Portuguese is Brazilian unless it names another country, Chinese is
 * Traditional for Taiwan, Hong Kong and Macau, any Norwegian is Bokmål. English otherwise. */
static int language_index(const char *tag) {
    char want[16] = {0}, base[8] = {0};
    size_t n = 0;
    for (; tag[n] && tag[n] != ',' && tag[n] != ';' && tag[n] != ' ' && n + 1 < sizeof want; n++)
        want[n] = tag[n] == '_' ? '-' : (char)tolower((unsigned char)tag[n]);
    size_t length = strcspn(want, "-");
    if (!length || length >= sizeof base) return 0;
    memcpy(base, want, length);
    const char *code = base;
    if (!strcmp(base, "pt")) code = !want[length] || strstr(want, "-br") ? "pt-BR" : "pt-PT";
    else if (!strcmp(base, "zh")) code = strstr(want, "hant") || strstr(want, "-tw") || strstr(want, "-hk") || strstr(want, "-mo") ? "zh-Hant" : "zh-Hans";
    else if (!strcmp(base, "no") || !strcmp(base, "nn")) code = "nb";
    for (int i = 0; i < SF_LANGUAGES; i++)
        if (!strcmp(sf_language_codes[i], code)) return i;
    return 0;
}

#ifndef SF_PORT
#define SF_PORT 34179
#endif
#ifndef SF_LIVE_TTL
#define SF_LIVE_TTL 45
#endif
/* The trust code and the token it unlocks last until the helper stops or its computers are
 * forgotten on the console page. The code is read on other threads too: copy it with current_code. */
static char trust_code[7], token[65];
static pthread_mutex_t code_lock = PTHREAD_MUTEX_INITIALIZER;
static int attempts;
static time_t attempt_window;
static pthread_mutex_t pair_lock = PTHREAD_MUTEX_INITIALIZER;
static volatile sig_atomic_t stopping;
static struct { bool active, repaired; char proof[65]; struct sf_user user; double until,check_at,started; } live_session;
static double monotonic_seconds(void) {struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec+t.tv_nsec/1e9;}
static bool same_identity(const struct sf_user *a,const struct sf_user *b) {return a->id==b->id&&a->slot==b->slot&&a->account==b->account;}
static void stop_signal(int sig) {(void)sig;stopping=1;}
static void random_hex(char out[65]) {
    unsigned char random[32]; arc4random_buf(random, sizeof random);
    for (size_t i = 0; i < sizeof random; i++) snprintf(out + 2*i, 3, "%02x", random[i]);
}
static void current_code(char out[7]) {
    pthread_mutex_lock(&code_lock); memcpy(out, trust_code, 7); pthread_mutex_unlock(&code_lock);
}
static void new_code(void) {
    char code[7]; snprintf(code, sizeof code, "%06u", arc4random_uniform(1000000));
    pthread_mutex_lock(&code_lock); memcpy(trust_code, code, 7); pthread_mutex_unlock(&code_lock);
    random_hex(token);
}
/* The helper's own folder; Orbit Link's folder is inside it. */
static void helper_folder(char dir[256]) {
    sf_link_directory(dir);
    char *slash = strrchr(dir, '/'); if (slash) *slash = 0;
}
/* A short log of what the helper did and why, so a failed stream can be explained
 * afterwards: helper.log in the helper's folder, with the file before it kept as
 * helper.log.1, about 64 KiB in total. Every line is fixed text with numbers: never a
 * trust code, key, address, name or account ID. The trusted computer reads it for its
 * diagnostics file (GET /v1/log). */
#ifndef SF_LOG_LIMIT
#define SF_LOG_LIMIT 32768
#endif
static pthread_mutex_t log_lock = PTHREAD_MUTEX_INITIALIZER;
static void log_paths(char path[300], char old[304]) {
    char dir[256]; helper_folder(dir);
    snprintf(path, 300, "%s/helper.log", dir);
    snprintf(old, 304, "%s.1", path);
}
static void helper_log(const char *format, ...) {
    char path[300], old[304], line[256];
    log_paths(path, old);
    va_list args; va_start(args, format);
    int n = snprintf(line, sizeof line - 1, "[%ld] ", (long)time(NULL));
    if (n > 0 && (size_t)n < sizeof line - 1) vsnprintf(line + n, sizeof line - 1 - (size_t)n, format, args);
    va_end(args);
    size_t length = strlen(line); line[length++] = '\n';
    pthread_mutex_lock(&log_lock);
    struct stat st; if (!lstat(path, &st) && st.st_size > SF_LOG_LIMIT) rename(path, old);
    int fd = open(path, O_WRONLY|O_CREAT|O_APPEND|O_NOFOLLOW, 0600);
    if (fd >= 0) { if (write(fd, line, length) < 0) {} close(fd); }
    pthread_mutex_unlock(&log_lock);
}
static struct {
    bool running, cancel;
    int state; /* 0 idle, 1 initializing, 2 ready, 3 complete, 4 failed, 5 expired, 6 cancelled */
    int error;
    uint32_t pin;
    struct sf_user user;
} pairing;

static int send_all(int fd, const void *data, size_t size) {
    const char *p = data;
    while (size) {
        ssize_t n = send(fd, p, size, 0);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        p += n; size -= (size_t)n;
    }
    return 0;
}
static void response_data(int fd, int status, const char *type, const void *body, size_t size) {
    char header[768];
    int n = snprintf(header, sizeof header,
        "HTTP/1.1 %d Response\r\nContent-Type: %s\r\nContent-Length: %zu\r\n"
        "Connection: close\r\nCache-Control: no-store\r\nX-Content-Type-Options: nosniff\r\n"
        "Content-Security-Policy: default-src 'none'; img-src 'self'; font-src 'self'; style-src 'self'; "
        "frame-ancestors 'none'; base-uri 'none'; form-action 'self'\r\n\r\n",
        status, type, size);
    if (!send_all(fd, header, (size_t)n)) send_all(fd, body, size);
}
static void response(int fd, int status, const char *type, const char *body) {
    response_data(fd, status, type, body, strlen(body));
}
static void error_response(int fd, int status, const char *code) {
    char body[128]; snprintf(body, sizeof body, "{\"code\":\"%s\"}", code);
    response(fd, status, "application/json", body);
}
/* The log for a trusted computer: the older file, then the current one. */
static void log_response(int fd) {
    char path[300], old[304];
    log_paths(path, old);
    size_t cap = 2 * (SF_LOG_LIMIT + 512), used = 0;
    char *raw = malloc(cap), *body = malloc(2 * cap + 16);
    if (!raw || !body) { free(raw); free(body); error_response(fd, 500, "log"); return; }
    const char *files[] = {old, path};
    pthread_mutex_lock(&log_lock);
    for (int i = 0; i < 2; i++) {
        int file = open(files[i], O_RDONLY|O_NOFOLLOW);
        if (file < 0) continue;
        ssize_t n;
        while (used < cap && (n = read(file, raw + used, cap - used)) > 0) used += (size_t)n;
        close(file);
    }
    pthread_mutex_unlock(&log_lock);
    size_t size = 8; memcpy(body, "{\"log\":\"", size);
    for (size_t i = 0; i < used; i++) {
        unsigned char c = (unsigned char)raw[i];
        if (c == '\n') { body[size++] = '\\'; body[size++] = 'n'; }
        else if (c >= 32 && c < 127 && c != '"' && c != '\\') body[size++] = (char)c;
    }
    memcpy(body + size, "\"}", 2); size += 2;
    response_data(fd, 200, "application/json", body, size);
    free(raw); free(body);
}
static bool equal(const char *a, const char *b) {
    size_t n = strlen(a); if (n != strlen(b)) return false;
    unsigned char diff = 0;
    for (size_t i = 0; i < n; i++) diff |= (unsigned char)a[i] ^ (unsigned char)b[i];
    return diff == 0;
}
static void base64(uint64_t id, char out[13]) {
    const char *table = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    unsigned char bytes[9] = {0};
    for (int i = 0; i < 8; i++) bytes[i] = (unsigned char)(id >> (8 * i));
    for (int i = 0, j = 0; i < 9; i += 3) {
        unsigned v = (unsigned)bytes[i] << 16 | (unsigned)bytes[i+1] << 8 | bytes[i+2];
        out[j++] = table[(v >> 18) & 63]; out[j++] = table[(v >> 12) & 63];
        out[j++] = table[(v >> 6) & 63]; out[j++] = table[v & 63];
    }
    out[11] = '='; out[12] = 0;
}
static void user_json(const struct sf_user *u, char *out, size_t cap) {
    char name[400], id[13]; size_t n = 0;
    for (size_t i = 0; u->name[i] && i < sizeof u->name; i++) {
        unsigned char c = (unsigned char)u->name[i];
        if (c == '"' || c == '\\' || c < 32)
            n += (size_t)snprintf(name+n, sizeof name-n, "\\u%04x", c);
        else name[n++] = (char)c;
    }
    name[n] = 0; base64(u->account, id);
    snprintf(out, cap, "\"user\":\"%s\",\"user_id\":%d,\"account_id\":\"%s\","
             "\"activated\":%s,\"remote_play_enabled\":%s", name, u->id, id,
             u->account ? "true" : "false", u->enabled ? "true" : "false");
}
static bool pair_cancelled(void) {
    pthread_mutex_lock(&pair_lock);
    bool cancelled=pairing.cancel;
    pthread_mutex_unlock(&pair_lock);
    return cancelled;
}
static bool pair_user_matches(void) {
    struct sf_user current;
    return !sf_user(&current) && current.id==pairing.user.id &&
        current.slot==pairing.user.slot && current.account==pairing.user.account;
}
static void *pair_worker(void *unused) {
    (void)unused;
    int result = sf_pair_init();
    uint32_t pin = 0;
    bool generated=false;
    if (!result && !pair_cancelled()) {
        if(!pair_user_matches())result=-ESTALE;
        else {
            sf_pair_cancel();
            if(!pair_cancelled()) {
                result=sf_pair_generate(&pin);
                generated=!result;
                if(!result && !pair_user_matches())result=-ESTALE;
            }
        }
    }
    pthread_mutex_lock(&pair_lock);
    pairing.error = result;
    pairing.pin = pin;
    pairing.state = result ? 4 : pairing.cancel ? 6 : 2;
    pthread_mutex_unlock(&pair_lock);
    time_t until = time(NULL) + 120;
    while (!result && generated && time(NULL) < until) {
        if(pair_cancelled())break;
        int state = 0, code = 0;
        if (!pair_user_matches()) {
            result = -ESTALE;
        } else {
            result = sf_pair_confirm(&state, &code);
            if (!result && state == 2) {
                if(!pair_user_matches()){result=-ESTALE;break;}
                if(pair_cancelled())break;
                pthread_mutex_lock(&pair_lock); pairing.state = 3; pthread_mutex_unlock(&pair_lock);
                { int lang = notify_lang; sf_notify(T("Orbit Play: device paired locally.")); } break;
            }
            if (!result && (state == 3 || state == 4)) result = code ? code : -EIO;
        }
        if (result) break;
        sleep(1);
    }
    if(generated)sf_pair_cancel();
    pthread_mutex_lock(&pair_lock);
    int restore=sf_live_end();
    if(restore){result=restore;pairing.state=4;pairing.error=restore;}
    if (pairing.state != 3) { pairing.state = result ? 4 : pairing.cancel ? 6 : 5; pairing.error = result; }
    helper_log("pairing %s (code %d)", pairing.state == 3 ? "finished" : pairing.state == 6 ? "cancelled" :
               pairing.state == 5 ? "ran out of time" : "failed", pairing.error);
    pairing.running = false;
    pthread_mutex_unlock(&pair_lock);
    return NULL;
}
/* The whole live repair covers only the verified 13.60 layout; other firmware
 * gets the Remote Play permission alone. When neither can be done, it stops
 * with nothing left changed and pairing or playback continues with the
 * console's own account state. */
static int live_acquire(const struct sf_user *user, bool *repaired) {
    int e=sf_live_begin(user);
    if(e==-ENOTSUP && !sf_live_pending()) { *repaired=false; return 0; }
    *repaired=!e;
    return e;
}
/* What a pairing or session answer says about it. */
static const char *live_fields(bool repaired) {
    return !repaired ? "\"live_repair\":false" : sf_live_mode()==2 ? "\"live_repair\":true,\"live_mode\":\"permission\""
                                                                    : "\"live_repair\":true,\"live_mode\":\"full\"";
}
static const char *live_words(void) {return sf_live_mode()==2?"Remote Play permission on, the rest as the PS5 has it":"live repair on";}
static void live_tick(void) {
    pthread_mutex_lock(&pair_lock);
    double now=monotonic_seconds();
    if(live_session.active&&now>=live_session.check_at) {
        live_session.check_at=now+1;
        struct sf_user user;
        bool silent=now>=live_session.until;
        if(silent||sf_logged_in_user(live_session.user.id,&user)||
           !same_identity(&user,&live_session.user)||!user.enabled) {
            live_session.active=false;live_session.until=0;
            int e=sf_live_end();
            helper_log("stream ended after %d s: %s%s",(int)(now-live_session.started),
                       silent?"the computer stopped answering":"its user logged out or turned Remote Play off",
                       e?" (settings not restored)":"");
        }
    }
    pthread_mutex_unlock(&pair_lock);
}
struct request {
    char method[8], path[64], authorization[96], code[16], host[80], proof[65], origin_value[80];
    char link_server[160], link_code[32], link_network[48];
    bool client, origin;
    int lang;
};
/* Bound both total bytes and elapsed time, reject ambiguous framing and duplicate fields. */
static int read_request(int fd, struct request *r) {
    char input[4096] = {0}; size_t used = 0;
    time_t deadline = time(NULL) + 4;
    while (!strstr(input, "\r\n\r\n")) {
        struct pollfd p = {.fd=fd, .events=POLLIN};
        if (time(NULL) >= deadline || poll(&p, 1, 250) < 0) return -1;
        if (!(p.revents & POLLIN)) continue;
        ssize_t n = recv(fd, input + used, sizeof input - used - 1, 0);
        if (n <= 0 || memchr(input + used, 0, (size_t)n)) return -1;
        used += (size_t)n; input[used] = 0;
        if (used == sizeof input - 1) return -1;
    }
    char *end = strstr(input, "\r\n\r\n");
    if (end + 4 != input + used) return -1;
    char *line_end = strstr(input, "\r\n"); *line_end = 0;
    char version[16], extra;
    if (sscanf(input, "%7s %63s %15s %c", r->method, r->path, version, &extra) != 3 || strcmp(version,"HTTP/1.1")) return -1;
    unsigned seen = 0;
    for (char *line = line_end + 2; line < end; line = line_end + 2) {
        line_end = strstr(line, "\r\n"); if (!line_end) return -1;
        *line_end = 0;
        char *colon = strchr(line, ':'); if (!colon || line[0] == ' ' || line[0] == '\t') return -1;
        *colon = 0; char *value = colon + 1;
        while (*value == ' ' || *value == '\t') value++;
        if (!strcasecmp(line,"Origin")) { r->origin = true; snprintf(r->origin_value, sizeof r->origin_value, "%s", value); }
        if (!strcasecmp(line,"Transfer-Encoding")) return -1;
        if (!strcasecmp(line,"Accept-Language")) r->lang = language_index(value);
        unsigned bit = 0; char *destination = NULL; size_t size = 0;
        if (!strcasecmp(line,"Authorization")) { bit=1; destination=r->authorization; size=sizeof r->authorization; }
        if (!strcasecmp(line,"X-Orbit-Play-Code")) { bit=2; destination=r->code; size=sizeof r->code; }
        if (!strcasecmp(line,"X-Orbit-Play-Client")) { bit=4; r->client=!strcmp(value,"1"); }
        if (!strcasecmp(line,"Content-Length")) { bit=8; if (strcmp(value,"0")) return -1; }
        if (!strcasecmp(line,"Host")) { bit=16; destination=r->host; size=sizeof r->host; }
        if (!strcasecmp(line,"X-Orbit-Play-Review")) { bit=32; destination=r->proof; size=sizeof r->proof; }
        if (!strcasecmp(line,"X-Orbit-Play-Link-Server")) { bit=64; destination=r->link_server; size=sizeof r->link_server; }
        if (!strcasecmp(line,"X-Orbit-Play-Link-Code")) { bit=128; destination=r->link_code; size=sizeof r->link_code; }
        if (!strcasecmp(line,"X-Orbit-Play-Link-Network")) { bit=256; destination=r->link_network; size=sizeof r->link_network; }
        if (bit && (seen & bit)) return -1;
        seen |= bit;
        if (destination) { if (strlen(value) >= size) return -1; strcpy(destination,value); }
    }
    return 0;
}
/* Orbit Link: play away from home. Network setup changes only on request of the trusted computer. */
static pthread_mutex_t link_lock = PTHREAD_MUTEX_INITIALIZER;
static int link_jobs;
struct link_job { int fd; int lang; char action[16]; char server[160], code[32], network[48]; };
void orbit_link_notify(const char *message) { sf_notify(message); }
static bool link_saved(void) {
    char dir[256], path[300]; struct stat st;
    sf_link_directory(dir); snprintf(path,sizeof path,"%s/orbit-link.json",dir);
    return !stat(path,&st);
}
/* Saved keys outlive the helper, which a trust code and its token do not. Eight of each kind
 * are kept, the newest ones:
 *  - a home key for each computer trusted with the trust code, so it needs no new code after
 *    the helper or the PS5 restarts; it opens the helper on the home network only;
 *  - an away key for each computer that set up play away from home (the trust code can't be
 *    read from there); it opens the helper only on connections that come through Orbit Link.
 * The console page's Trusted computers forgets them all. */
#define SAVED_KEYS 8
struct key_store { const char *file; bool link_folder; int count; /* -1: not read yet */ char keys[SAVED_KEYS][65]; };
static pthread_mutex_t keys_lock = PTHREAD_MUTEX_INITIALIZER;
static struct key_store home_keys = {.file="home-keys", .count=-1};
static struct key_store away_keys = {.file="away-keys", .link_folder=true, .count=-1};
static void keys_folder(const struct key_store *store, char dir[256]) {
    if (store->link_folder) sf_link_directory(dir); else helper_folder(dir);
}
static void keys_path(const struct key_store *store, char path[300]) {
    char dir[256]; keys_folder(store,dir); snprintf(path,300,"%s/%s",dir,store->file);
}
static bool hex64(const char *text) {
    if (strlen(text) != 64) return false;
    for (const char *c = text; *c; c++) if (!strchr("0123456789abcdef", *c)) return false;
    return true;
}
static void keys_read_locked(struct key_store *store) {
    if (store->count >= 0) return;
    store->count = 0;
    char path[300]; keys_path(store, path);
    FILE *file = fopen(path, "r"); if (!file) return;
    char line[80];
    while (store->count < SAVED_KEYS && fgets(line, sizeof line, file)) {
        line[strcspn(line, "\r\n")] = 0;
        if (hex64(line)) snprintf(store->keys[store->count++], 65, "%s", line);
    }
    fclose(file);
}
static int keys_write_locked(const struct key_store *store) {
    char dir[256], path[300], temporary[310]; keys_path(store, path); snprintf(temporary,sizeof temporary,"%s.new",path);
    keys_folder(store, dir);
    if (mkdir(dir, 0700) && errno != EEXIST) return -1;
    int fd = open(temporary, O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW, 0600); if (fd < 0) return -1;
    int e = 0;
    for (int i = 0; i < store->count && !e; i++) {
        char line[65]; memcpy(line, store->keys[i], 64); line[64] = '\n';
        if (write(fd, line, sizeof line) != (ssize_t)sizeof line) e = -1;
    }
    if (!e) e = fsync(fd);
    close(fd);
    if (!e) e = rename(temporary, path);
    if (e) unlink(temporary);
    return e;
}
static bool keys_trusted(struct key_store *store, const char *authorization) {
    if (strncmp(authorization, "Bearer ", 7) || !hex64(authorization + 7)) return false;
    pthread_mutex_lock(&keys_lock); keys_read_locked(store);
    bool found = false;
    for (int i = 0; i < store->count; i++) found |= equal(authorization + 7, store->keys[i]);
    pthread_mutex_unlock(&keys_lock);
    return found;
}
/* The newest keys are kept; the computer with the oldest is trusted with the code again. */
static int keys_issue(struct key_store *store, char key[65]) {
    random_hex(key);
    pthread_mutex_lock(&keys_lock); keys_read_locked(store);
    if (store->count == SAVED_KEYS) { memmove(store->keys[0], store->keys[1], sizeof store->keys[0] * (SAVED_KEYS - 1)); store->count--; }
    snprintf(store->keys[store->count++], 65, "%s", key);
    int e = keys_write_locked(store);
    /* A key that could not be saved must not work until the next restart only. */
    if (e) store->count--;
    pthread_mutex_unlock(&keys_lock);
    return e;
}
/* One computer's own key, by its request. */
static int keys_remove(struct key_store *store, const char *key) {
    pthread_mutex_lock(&keys_lock); keys_read_locked(store);
    int kept = 0;
    for (int i = 0; i < store->count; i++)
        if (!equal(key, store->keys[i])) { if (kept != i) memcpy(store->keys[kept], store->keys[i], sizeof store->keys[0]); kept++; }
    store->count = kept;
    int e = keys_write_locked(store);
    pthread_mutex_unlock(&keys_lock);
    return e;
}
static int keys_count(struct key_store *store) {
    pthread_mutex_lock(&keys_lock); keys_read_locked(store);
    int count = store->count;
    pthread_mutex_unlock(&keys_lock);
    return count;
}
/* Forgets every key. A file that can't be removed is emptied, so no key returns at the next start. */
static int keys_clear(struct key_store *store) {
    char path[300]; keys_path(store, path);
    pthread_mutex_lock(&keys_lock);
    store->count = 0;
    int e = unlink(path) && errno != ENOENT ? keys_write_locked(store) : 0;
    pthread_mutex_unlock(&keys_lock);
    return e;
}
/* Boot guard: a marker exists while Orbit Link is starting. If the helper ends
 * before the marker clears (30 seconds later), the next start leaves Orbit Link
 * off instead of ending again, and says so. */
static double link_guard_until;
static void link_marker(char path[300]) { char dir[256]; sf_link_directory(dir); snprintf(path,300,"%s/starting",dir); }
static void link_guard_begin(void) {
    char dir[256], path[300]; sf_link_directory(dir); link_marker(path);
    if (mkdir(dir, 0700) && errno != EEXIST) return;
    int fd = open(path, O_WRONLY|O_CREAT|O_TRUNC, 0600); if (fd >= 0) close(fd);
    pthread_mutex_lock(&link_lock); link_guard_until = monotonic_seconds() + 30; pthread_mutex_unlock(&link_lock);
}
static void link_guard_tick(void) {
    pthread_mutex_lock(&link_lock);
    bool done = link_guard_until && monotonic_seconds() >= link_guard_until;
    if (done) link_guard_until = 0;
    pthread_mutex_unlock(&link_lock);
    if (done) { char path[300]; link_marker(path); unlink(path); }
}
static char *link_call(const struct link_job *job) {
    char dir[256]; sf_link_directory(dir);
    if (orbit_link_start(dir)) return NULL;
    const char *fields[8]; size_t pairs = 0;
#define LINK_FIELD(name, value) do { fields[2*pairs] = (name); fields[2*pairs+1] = (value); pairs++; } while (0)
    if (!strcmp(job->action,"setup")) {
        if (job->server[0]) LINK_FIELD("server", job->server); else LINK_FIELD("server_choice", "public");
        if (job->code[0]) { LINK_FIELD("mode", "join"); LINK_FIELD("code", job->code); }
        else { LINK_FIELD("mode", "create"); LINK_FIELD("create", job->network[0] ? job->network : "Home"); }
    }
#undef LINK_FIELD
    if (!strcmp(job->action,"setup") || !strcmp(job->action,"restart")) link_guard_begin();
    return orbit_link_call(job->action, fields, pairs);
}
static void link_reply(int fd, char *answer) {
    if (!answer) { error_response(fd,503,"link_unavailable"); return; }
    response(fd, strstr(answer,"\"ok\":false") ? 409 : 200, "application/json", answer);
    orbit_link_free(answer);
}
static void away_code(char *out, size_t cap, int lang);
static void away_page(int fd, int lang, const char *away);
/* Setup and invitations wait for the Orbit Link server; keep the helper answering meanwhile. */
static void *link_worker(void *argument) {
    struct link_job *job = argument;
    if (!strcmp(job->action,"away")) {
        /* The console page's Get a code: it may set up Orbit Link and waits for an invitation. */
        char away[2048]; away_code(away,sizeof away,job->lang);
        away_page(job->fd,job->lang,away);
    } else {
        char *answer = link_call(job);
        /* Leaving the network also ends every computer's access from away. */
        if (answer && !strcmp(job->action,"leave") && !strstr(answer,"\"ok\":false")) keys_clear(&away_keys);
        link_reply(job->fd, answer);
    }
    close(job->fd); free(job);
    pthread_mutex_lock(&link_lock); link_jobs--; pthread_mutex_unlock(&link_lock);
    return NULL;
}
static bool link_start(int fd, struct link_job *job);
static void link_route(int fd, const struct request *r, bool away_auth) {
    if (!strcmp(r->path,"/v1/link") && !strcmp(r->method,"GET")) {
        struct link_job job = {.fd=fd, .action="status"};
        link_reply(fd, link_call(&job)); return;
    }
    const char *action = r->path + strlen("/v1/link/");
    if (!strcmp(action,"key")) {
        if (strcmp(r->method,"POST")) { error_response(fd,405,"method"); return; }
        /* Only for a computer trusted at home or with the trust code: an away key alone
         * must not mint more, or one computer could push out the others. */
        if (away_auth) { error_response(fd,403,"link_home"); return; }
        char key[65], body[96];
        if (keys_issue(&away_keys,key)) { error_response(fd,500,"link_key"); return; }
        snprintf(body,sizeof body,"{\"key\":\"%s\"}",key);
        response(fd,200,"application/json",body); return;
    }
    if (strcmp(action,"setup") && strcmp(action,"invite") && strcmp(action,"leave") && strcmp(action,"restart")) {
        error_response(fd,404,"route"); return;
    }
    if (strcmp(r->method,"POST")) { error_response(fd,405,"method"); return; }
    struct link_job *job = calloc(1, sizeof *job);
    if (!job) { error_response(fd,503,"link_busy"); return; }
    snprintf(job->action,sizeof job->action,"%s",action);
    snprintf(job->server,sizeof job->server,"%s",r->link_server);
    snprintf(job->code,sizeof job->code,"%s",r->link_code);
    snprintf(job->network,sizeof job->network,"%s",r->link_network);
    if (!link_start(fd, job)) error_response(fd,503,"link_busy");
}
/* Runs a job on its own thread, which answers on a copy of fd. False (and the job freed) when
 * four are already waiting or no thread could start; the caller then answers itself. */
static bool link_start(int fd, struct link_job *job) {
    pthread_mutex_lock(&link_lock);
    bool full = link_jobs >= 4;
    if (!full) link_jobs++;
    pthread_mutex_unlock(&link_lock);
    job->fd = full ? -1 : dup(fd);
    pthread_t thread; pthread_attr_t attributes;
    if (job->fd >= 0 && !pthread_attr_init(&attributes)) {
        pthread_attr_setdetachstate(&attributes, PTHREAD_CREATE_DETACHED);
        /* Orbit Link's Rust code (TLS, JSON) needs more than a small default stack. */
        pthread_attr_setstacksize(&attributes, 1 << 20);
        int e = pthread_create(&thread, &attributes, link_worker, job);
        pthread_attr_destroy(&attributes);
        if (!e) return true;
    }
    if (job->fd >= 0) close(job->fd);
    if (!full) { pthread_mutex_lock(&link_lock); link_jobs--; pthread_mutex_unlock(&link_lock); }
    free(job);
    return false;
}
/* The console page: address and trust code. */
static void console_page(int fd, int lang) {
    char body[SF_PAGE_MAX + 1280],address[16]={0},network[1024];
    struct in_addr parsed;
    if(!sf_local_address(address) && inet_pton(AF_INET,address,&parsed)==1)
        snprintf(network,sizeof network,"<p class='label' id='address-label'>%s</p>"
                 "<div class='address%s' aria-labelledby='address-label'>%s</div>",
                 T("Console address"),strlen(address)>12?" long":"",address);
    else
        snprintf(network,sizeof network,"<p class='label'>%s</p><p class='unavailable'>%s</p>"
                 "<p class='network-help'>%s</p>",T("Console address"),T("Local IP unavailable"),
                 T("Check PS5 Settings → Network → Connection Status, then reopen this page."));
    char code[7]; current_code(code);
    int size=snprintf(body,sizeof body,sf_web_pages[lang],network,code,SF_VERSION);
    if(size<0 || (size_t)size>=sizeof body){error_response(fd,500,"page");return;}
    response_data(fd,200,"text/html; charset=utf-8",body,(size_t)size);
}
/* The play-away-from-home page: an away code, beside the trust code. */
static void away_page(int fd, int lang, const char *away) {
    char body[SF_PAGE_MAX + 2304], code[7]; current_code(code);
    int size=snprintf(body,sizeof body,sf_away_pages[lang],away,code,SF_VERSION);
    if(size<0 || (size_t)size>=sizeof body){error_response(fd,500,"page");return;}
    response_data(fd,200,"text/html; charset=utf-8",body,(size_t)size);
}
/* The trusted computers page: how many computers connect without a new trust code, and
 * forgetting them. A computer that set up play away from home counts in both lines. */
static void computers_page(int fd, int lang, const char *notice) {
    char body[SF_PAGE_MAX + 2304], block[2048];
    int home = keys_count(&home_keys), away = keys_count(&away_keys);
    if (notice) snprintf(block, sizeof block, "<p class='away-help'>%s</p>", notice);
    else if (!home && !away)
        snprintf(block, sizeof block, "<p class='away-help'>%s</p>",
                 T("No computer is saved on this PS5. One is saved each time you trust a computer with the code."));
    else
        snprintf(block, sizeof block, "<p class='label'>%s</p>"
                 "<p class='saved'>%s: %d<br>%s: %d</p>"
                 "<form method='post' action='/forget-computers'><button type='submit'>%s</button></form>",
                 T("Saved on this PS5"), T("At home"), home, T("Away from home"), away, T("Forget computers"));
    int size=snprintf(body,sizeof body,sf_computers_pages[lang],block,SF_VERSION);
    if(size<0 || (size_t)size>=sizeof body){error_response(fd,500,"page");return;}
    response_data(fd,200,"text/html; charset=utf-8",body,(size_t)size);
}
static void save_trust_code(void);
/* Ends every computer's access at once: saved keys, the token of computers trusted since this
 * helper started, and the code they used. A stream in progress stops when its computer's
 * next renewal is refused. */
static int forget_computers(void) {
    int e = keys_clear(&home_keys);
    if (keys_clear(&away_keys)) e = -1;
    new_code();
    save_trust_code();
    helper_log("trusted computers: all were forgotten on the PS5, with a new trust code%s", e ? " (saved keys not removed)" : "");
    return e;
}
/* A line of help above the button that asks for an away code. */
static void away_ask(char *out, size_t cap, const char *help, const char *button) {
    snprintf(out, cap, "<p class='away-help'>%s</p><form method='post' action='/away-code'>"
             "<button type='submit' autofocus>%s</button></form>", help, button);
}
/* Copies a string field of an Orbit Link answer that holds only code characters. */
static bool link_code_field(const char *json, char *out, size_t cap) {
    const char *at = json ? strstr(json, "\"code\":\"") : NULL;
    if (!at) return false;
    at += 8; size_t n = 0;
    while (at[n] && at[n] != '"' && n + 1 < cap) {
        char c = at[n];
        if (!((c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '-')) return false;
        out[n] = c; n++;
    }
    out[n] = 0;
    return at[n] == '"' && n >= 4;
}
/* Turns on Orbit Link (Orbit Play's server) if needed and gets a one-time code for another computer. */
static void away_code(char *out, size_t cap, int lang) {
    struct link_job status = {.fd=-1, .action="status"};
    char *answer = link_call(&status);
    if (!answer) { away_ask(out, cap, T("Play away from home could not start on this PS5. Restart the helper and try again."), T("Try again")); return; }
    bool configured = strstr(answer, "\"configured\":true") != NULL;
    orbit_link_free(answer);
    if (!configured) {
        struct link_job setup = {.fd=-1, .action="setup"};
        answer = link_call(&setup);
        bool joined = answer && !strstr(answer, "\"ok\":false");
        if (answer) orbit_link_free(answer);
        if (!joined) { away_ask(out, cap, T("This PS5 couldn't reach Orbit Play's server. Check its internet connection and try again."), T("Try again")); return; }
    }
    struct link_job invite = {.fd=-1, .action="invite"};
    answer = link_call(&invite);
    char code[32];
    const char *seconds = answer ? strstr(answer, "\"expires_in\":") : NULL;
    int minutes = seconds ? (atoi(seconds + 13) + 59) / 60 : 0;
    if (!link_code_field(answer, code, sizeof code)) {
        if (answer) orbit_link_free(answer);
        away_ask(out, cap, T("This PS5 couldn't get a code from Orbit Play's server. Check its internet connection and try again."), T("Try again"));
        return;
    }
    orbit_link_free(answer);
    char number[12], works[320];
    snprintf(number, sizeof number, "%d", minutes > 0 ? minutes : 30);
    fill(works, sizeof works, T("Works once, for {minutes} minutes."), "{minutes}", number);
    snprintf(out, cap, "<p class='label'>%s</p><div class='code away-code'>%s</div>"
             "<p class='away-help'>%s</p>", T("Away code"), code, works);
}
static void handle(int fd, const struct sockaddr_in *peer) {
    struct request r = {0};
    if (read_request(fd,&r)) { error_response(fd,400,"request"); return; }
    /* Orbit Link's connections for other devices also come from loopback; they are not this console's browser.
     * Checked after the request arrived: Orbit Link registers a connection before sending anything on it. */
    bool tunnel = ntohl(peer->sin_addr.s_addr)==INADDR_LOOPBACK && orbit_link_is_tunnel(ntohs(peer->sin_port));
    bool local = ntohl(peer->sin_addr.s_addr)==INADDR_LOOPBACK && !tunnel;
    if (strcmp(r.method,"GET") && strcmp(r.method,"POST")) { error_response(fd,405,"method"); return; }
    char local_host[80]; snprintf(local_host,sizeof local_host,"127.0.0.1:%d",SF_PORT);
    if (!strcmp(r.method,"GET") && local && !strcmp(r.host,local_host)) {
        int lang = r.lang;
        if (!strcmp(r.path,"/")) { console_page(fd, lang); return; }
        if (!strcmp(r.path,"/away")) {
            char offer[1536];
            away_ask(offer, sizeof offer, T("Get a one-time code for your computer. This also turns on play away from home on this console."), T("Get a code"));
            away_page(fd, lang, offer); return;
        }
        if (!strcmp(r.path,"/computers")) { computers_page(fd, lang, NULL); return; }
        for(size_t i=0;i<sizeof sf_web_assets/sizeof sf_web_assets[0];i++) {
            if(!strcmp(r.path,sf_web_assets[i].path)) {
                response_data(fd,200,sf_web_assets[i].type,sf_web_assets[i].data,sf_web_assets[i].size);return;
            }
        }
    }
    /* The console pages' own buttons: only from this console's browser and pages. */
    bool page_post = !strcmp(r.method,"POST") && local && !strcmp(r.host,local_host);
    char origin[96]; snprintf(origin,sizeof origin,"http://%s",local_host);
    int lang = r.lang;
    if (page_post && !strcmp(r.path,"/forget-computers")) {
        if (r.origin && strcmp(r.origin_value,origin)) { error_response(fd,403,"origin"); return; }
        computers_page(fd, lang, forget_computers()
            ? T("This PS5 could not remove its saved computers. Restart the PS5 and try again.")
            : T("Every computer was forgotten. Each one needs the new trust code."));
        return;
    }
    if (page_post && !strcmp(r.path,"/away-code")) {
        if (r.origin && strcmp(r.origin_value,origin)) { error_response(fd,403,"origin"); return; }
        /* Setting up and inviting wait for the server: on a worker, so the helper keeps answering. */
        struct link_job *job = calloc(1, sizeof *job);
        if (job) { snprintf(job->action,sizeof job->action,"away"); job->lang = lang; }
        if (!job || !link_start(fd, job)) {
            char busy[1536];
            away_ask(busy, sizeof busy, T("This PS5 is busy with play away from home. Try again in a moment."), T("Try again"));
            away_page(fd, lang, busy);
        }
        return;
    }
    if (r.origin || !r.client) { error_response(fd,403,"client"); return; }
    if (!strcmp(r.path,"/v1/health") && !strcmp(r.method,"GET")) {
        char body[192];
        snprintf(body,sizeof body,"{\"app\":\"orbit-play\",\"protocol\":3,\"version\":\"" SF_VERSION "\",\"pid\":%ld,\"setup_available\":%s,\"link\":true}",(long)getpid(),sf_preparation_available()?"true":"false");
        response(fd,200,"application/json",body); return;
    }
    if (!strcmp(r.path,"/v1/unlock") && !strcmp(r.method,"POST")) {
        time_t now = time(NULL);
        if (now - attempt_window >= 60) { attempts=0; attempt_window=now; }
        if (attempts >= 5) {
            /* Logged once a minute, so guessing can't push everything else out of the log. */
            if (attempts == 5) { attempts = 6; helper_log("trust code: too many wrong tries, none accepted for a minute"); }
            error_response(fd,429,"rate_limit"); return;
        }
        attempts++;
        char code[7]; current_code(code);
        if (!equal(r.code,code)) { helper_log("trust code: a wrong code was refused"); error_response(fd,403,"code"); return; }
        helper_log("trust code: a computer was trusted%s", tunnel ? " through play away from home" : "");
        char body[128]; snprintf(body,sizeof body,"{\"token\":\"%s\"}",token);
        response(fd,200,"application/json",body); return;
    }
    /* Three ways in: the trust code's token, a home key (never through Orbit Link) or an
     * away key (only through Orbit Link). */
    char bearer[80]; snprintf(bearer,sizeof bearer,"Bearer %s",token);
    bool code_auth = equal(r.authorization,bearer);
    bool home_auth = !code_auth && !tunnel && keys_trusted(&home_keys,r.authorization);
    bool away_auth = !code_auth && !home_auth && tunnel && keys_trusted(&away_keys,r.authorization);
    if (!code_auth && !home_auth && !away_auth) { error_response(fd,401,"locked"); return; }
    if (!strcmp(r.path,"/v1/trust/key") && !strcmp(r.method,"POST")) {
        /* One key for each time the trust code is entered: a saved key can't mint more, or
         * one computer could push out the others. */
        if (!code_auth) { error_response(fd,403,"trust_code"); return; }
        char key[65], body[96];
        if (keys_issue(&home_keys,key)) { helper_log("trusted computers: a key could not be saved"); error_response(fd,500,"trust_key"); return; }
        helper_log("trusted computers: a computer was saved");
        snprintf(body,sizeof body,"{\"key\":\"%s\"}",key);
        response(fd,200,"application/json",body); return;
    }
    if (!strcmp(r.path,"/v1/trust/forget") && !strcmp(r.method,"POST")) {
        /* A computer removing its own home key, when it forgets this PS5. */
        if (away_auth) { error_response(fd,403,"link_home"); return; }
        if (home_auth) {
            if (keys_remove(&home_keys,r.authorization+7)) { error_response(fd,500,"trust_key"); return; }
            helper_log("trusted computers: a computer asked to be forgotten");
        }
        response(fd,200,"application/json","{\"state\":\"forgotten\"}"); return;
    }
    if (!strcmp(r.path,"/v1/log") && !strcmp(r.method,"GET")) { log_response(fd); return; }
    if (!strcmp(r.path,"/v1/link") || !strncmp(r.path,"/v1/link/",9)) { link_route(fd,&r,away_auth); return; }
    if (!strcmp(r.path,"/v1/diagnostics") && !strcmp(r.method,"GET")) {
        pthread_mutex_lock(&pair_lock);
        char body[512];snprintf(body,sizeof body,"{\"protocol\":3,\"pair_state\":%d,\"native_code\":%d,\"preparation_native_code\":%d,\"preparation_key\":%d,\"preparation_step\":%d,\"live_native_code\":%d,\"live_step\":%d,\"live_pending\":%s}",pairing.state,pairing.error,sf_preparation_native_error(),sf_preparation_error_key(),sf_preparation_error_step(),sf_live_error(),sf_live_step(),sf_live_pending()?"true":"false");
        pthread_mutex_unlock(&pair_lock);
        response(fd,200,"application/json",body);return;
    }
    if (!strcmp(r.path,"/v1/cancel") && !strcmp(r.method,"POST")) {
        pthread_mutex_lock(&pair_lock);pairing.cancel=true;pthread_mutex_unlock(&pair_lock);
        response(fd,202,"application/json","{\"state\":\"cancelling\"}");return;
    }
    if (!strcmp(r.path,"/v1/session/end") && !strcmp(r.method,"POST")) {
        pthread_mutex_lock(&pair_lock);
        if(!r.proof[0]||!equal(r.proof,live_session.proof)||pairing.running) {
            pthread_mutex_unlock(&pair_lock);error_response(fd,409,"session_expired");return;
        }
        bool streaming=live_session.active;
        live_session.active=false;int e=sf_live_end();
        if(streaming||e)helper_log("stream ended by the computer after %d s%s",streaming?(int)(monotonic_seconds()-live_session.started):0,
                                   e?" (settings not restored)":"");
        pthread_mutex_unlock(&pair_lock);
        if(e)error_response(fd,409,"live_recovery");
        else response(fd,200,"application/json","{\"state\":\"released\"}");
        return;
    }
    if (!strcmp(r.path,"/v1/games") && !strcmp(r.method,"GET")) {
        /* What a stream can start in: the installed games and apps, by title ID and name. */
        size_t cap=(size_t)SF_GAMES*1000;
        struct sf_game *games=malloc(SF_GAMES*sizeof *games);char *body=malloc(cap);
        int size=games&&body?sf_games_json(games,sf_games_scan(sf_games_root(),games,SF_GAMES),body,cap):-1;
        if(size<0)error_response(fd,500,"games");
        else response_data(fd,200,"application/json",body,(size_t)size);
        free(games);free(body);return;
    }
    if (!strcmp(r.path,"/v1/power/off") && !strcmp(r.method,"POST")) {
        /* Turning the PS5 off once the computer is done playing: never under a stream or pairing. */
        pthread_mutex_lock(&pair_lock);
        bool busy=pairing.running||live_session.active||sf_live_pending();
        pthread_mutex_unlock(&pair_lock);
        if(busy){error_response(fd,409,"streaming");return;}
        int e=sf_power_off();
        if(e){helper_log("the PS5 could not be turned off (code %d)",e);error_response(fd,409,"power_failed");return;}
        helper_log("turning the PS5 off for the computer");
        response(fd,202,"application/json","{\"state\":\"turning_off\"}");return;
    }
    if (!strcmp(r.path,"/v1/quit") && !strcmp(r.method,"POST")) {
        /* For the app replacing this helper with its own version: a trusted computer at home,
         * never during a stream or pairing. The usual shutdown then ends cleanly. */
        if(away_auth){error_response(fd,403,"link_home");return;}
        pthread_mutex_lock(&pair_lock);
        bool busy=pairing.running||live_session.active||sf_live_pending();
        pthread_mutex_unlock(&pair_lock);
        if(busy){error_response(fd,409,"streaming");return;}
        helper_log("stopping for a replacement helper");
        response(fd,202,"application/json","{\"state\":\"stopping\"}");
        stopping=1;
        return;
    }
    struct sf_user user;
    /* A stream in progress belongs to its user while they stay logged in, as with the
     * PS5's own Remote Play: someone else may play in the foreground meanwhile. */
    pthread_mutex_lock(&pair_lock);
    bool renewing=!strcmp(r.path,"/v1/session")&&!strcmp(r.method,"POST")&&live_session.active&&
                  r.proof[0]&&equal(r.proof,live_session.proof);
    int owner=live_session.user.id;
    pthread_mutex_unlock(&pair_lock);
    if (renewing) {
        if (sf_logged_in_user(owner,&user)) { error_response(fd,409,"session_expired"); return; }
    } else if (sf_user(&user)) { error_response(fd,409,"inactive"); return; }
    if (!strncmp(r.path,"/v1/games/",10) && !strcmp(r.method,"POST")) {
        /* A stream's game: only for the computer whose stream is running, as the user it
         * plays as while that user is in the foreground, and only a game from the list. */
        const char *rest=r.path+10;
        char id[10]={0};
        if(strlen(rest)!=16||strcmp(rest+9,"/launch")){error_response(fd,404,"route");return;}
        memcpy(id,rest,9);
        if(!sf_title_id(id)){error_response(fd,404,"game");return;}
        pthread_mutex_lock(&pair_lock);
        bool playing=live_session.active&&r.proof[0]&&equal(r.proof,live_session.proof)&&same_identity(&user,&live_session.user);
        pthread_mutex_unlock(&pair_lock);
        if(!playing){error_response(fd,409,"session_expired");return;}
        struct sf_game *games=malloc(SF_GAMES*sizeof *games);
        if(!games){error_response(fd,500,"games");return;}
        int count=sf_games_scan(sf_games_root(),games,SF_GAMES),listed=0;
        for(int i=0;i<count&&!listed;i++)listed=!strcmp(games[i].id,id);
        free(games);
        if(!listed){error_response(fd,404,"game");return;}
        int e=sf_game_launch(id,user.id);
        if(e){helper_log("a game could not be started for the stream (code %d)",e);error_response(fd,409,"game_failed");return;}
        helper_log("a game was started for the stream");
        response(fd,200,"application/json","{\"state\":\"started\"}");return;
    }
    int preparation_pending=0;
    if(!strcmp(r.path,"/v1/status") || !strcmp(r.path,"/v1/pair") || !strcmp(r.path,"/v1/session")) {
        preparation_pending=sf_preparation_pending(&user);
        if(preparation_pending<0){error_response(fd,409,"backup_invalid");return;}
    }
    if (!strcmp(r.path,"/v1/status") && !strcmp(r.method,"GET")) {
        char fields[768], body[880], firmware[8]; user_json(&user,fields,sizeof fields); sf_firmware(firmware);
        snprintf(body,sizeof body,"{%s,\"preparation_pending\":%s,\"firmware\":\"%s\"}",fields,preparation_pending?"true":"false",firmware); response(fd,200,"application/json",body); return;
    }
    if (!strcmp(r.path,"/v1/session")) {
        if(preparation_pending){helper_log("stream refused: account setup was interrupted and needs restoring");error_response(fd,409,"recovery_required");return;}
        if(!user.account||!user.enabled){helper_log("stream refused: Remote Play is off for this user");error_response(fd,409,"remote_play_disabled");return;}
        pthread_mutex_lock(&pair_lock);
        if(pairing.running){pthread_mutex_unlock(&pair_lock);error_response(fd,409,"busy");return;}
        double now=monotonic_seconds();
        if(!strcmp(r.method,"GET")) {
            if(live_session.active||sf_live_pending()) {
                bool active=live_session.active;pthread_mutex_unlock(&pair_lock);
                if(!active)helper_log("stream refused: settings from the last stream were not restored");
                error_response(fd,409,active?"busy":"live_recovery");return;
            }
            random_hex(live_session.proof);
            live_session.user=user;live_session.until=now+30;
            char fields[768],body[950];user_json(&user,fields,sizeof fields);
            snprintf(body,sizeof body,"{%s,\"proof\":\"%s\"}",fields,live_session.proof);
            pthread_mutex_unlock(&pair_lock);response(fd,200,"application/json",body);return;
        }
        if(!r.proof[0]||!equal(r.proof,live_session.proof)||now>=live_session.until||!same_identity(&user,&live_session.user)) {
            pthread_mutex_unlock(&pair_lock);
            helper_log("stream refused: its review ran out or the PS5 user changed");
            error_response(fd,409,"session_expired");return;
        }
        bool repaired=live_session.repaired,starting=!live_session.active;
        int e=starting?live_acquire(&user,&repaired):repaired?sf_live_check():0;
        int took=(int)((monotonic_seconds()-now)*1000);
        if(e) {
            /* The step and code of what failed, before the restore below can replace them. */
            int failed_step=sf_live_step(),failed_code=sf_live_error();
            live_session.active=false;live_session.repaired=false;(void)sf_live_end();
            bool pending=sf_live_pending();live_session.until=0;
            helper_log("stream %s (step %d, code %d, %d ms)%s",starting?"could not start":"stopped at a check",
                       failed_step,failed_code,took,pending?" (settings not restored)":"");
            pthread_mutex_unlock(&pair_lock);
            error_response(fd,409,pending?"live_recovery":"live_failed");return;
        }
        if(starting) {
            live_session.started=now;
            if(repaired)helper_log("stream started (%s, %d ms)",live_words(),took);
            else helper_log("stream started (live repair not used: step %d, code %d, %d ms)",sf_live_step(),sf_live_error(),took);
        }
        live_session.active=true;live_session.repaired=repaired;live_session.until=now+SF_LIVE_TTL;live_session.check_at=now+1;
        char body[128];snprintf(body,sizeof body,"{\"state\":\"active\",\"renew_after\":10,%s}",live_fields(repaired));
        pthread_mutex_unlock(&pair_lock);
        response(fd,200,"application/json",body);return;
    }
    if (!strcmp(r.path,"/v1/prepare") || !strcmp(r.path,"/v1/restore")) {
        // An active stream blocks account changes even when its live repair was skipped.
        pthread_mutex_lock(&pair_lock);bool busy=pairing.running||live_session.active||sf_live_pending();pthread_mutex_unlock(&pair_lock);
        if(busy){error_response(fd,409,"busy");return;}
        int restore=!strcmp(r.path,"/v1/restore");
        const char *error;
        if(!strcmp(r.method,"GET")) {
            char proof[65],fields[768],body[1200];int new_identity=0,recovering=0;
            error=sf_prepare_review(&user,restore,proof,&new_identity,&recovering);
            if(!error) {
                user_json(&user,fields,sizeof fields);
                snprintf(body,sizeof body,"{%s,\"proof\":\"%s\",\"new_identity\":%s,\"recovering\":%s}",fields,proof,new_identity?"true":"false",recovering?"true":"false");
                response(fd,200,"application/json",body);return;
            }
        } else {
            error=sf_prepare_commit(&user,restore,r.proof);
            if(!error) {
                helper_log("account setup: %s",restore?"settings restored":"settings saved");
                response(fd,200,"application/json","{\"state\":\"settings_saved\"}");return;
            }
        }
        /* The helper's own fixed error names, with the registry key, step and code behind them. */
        helper_log("account setup: %s %s failed (%s, key %d, step %d, code %d)",restore?"restore":"setup",
                   !strcmp(r.method,"GET")?"review":"save",error,sf_preparation_error_key(),
                   sf_preparation_error_step(),sf_preparation_native_error());
        error_response(fd,409,error);return;
    }
    if (!strcmp(r.path,"/v1/pair")) {
        if (preparation_pending) { error_response(fd,409,"recovery_required"); return; }
        if (!user.account) { error_response(fd,409,"activation_required"); return; }
        if (!user.enabled) { error_response(fd,409,"remote_play_disabled"); return; }
        pthread_mutex_lock(&pair_lock);
        if (!strcmp(r.method,"POST")) {
            if (pairing.running||live_session.active) { pthread_mutex_unlock(&pair_lock); error_response(fd,409,"busy"); return; }
            if(sf_live_pending()){pthread_mutex_unlock(&pair_lock);error_response(fd,409,"live_recovery");return;}
            if(!r.proof[0]||!equal(r.proof,live_session.proof)||monotonic_seconds()>=live_session.until||!same_identity(&user,&live_session.user)) {
                pthread_mutex_unlock(&pair_lock);error_response(fd,409,"session_expired");return;
            }
            /* Invalidate an unused playback review before pairing takes ownership. */
            live_session.proof[0]=0;live_session.until=0;
            bool repaired;
            int ready=live_acquire(&user,&repaired);
            if(ready){
                pairing.state=4;pairing.error=ready;bool pending=sf_live_pending();
                helper_log("pairing could not start (step %d, code %d)%s",sf_live_step(),sf_live_error(),pending?" (settings not restored)":"");
                pthread_mutex_unlock(&pair_lock);error_response(fd,409,pending?"live_recovery":"live_failed");return;
            }
            pairing.running=true; pairing.cancel=false; pairing.error=0; pairing.pin=0; pairing.state=1; pairing.user=user;
            if(repaired)helper_log("pairing started (%s)",live_words());
            else helper_log("pairing started (live repair not used: step %d, code %d)",sf_live_step(),sf_live_error());
            char started[128];snprintf(started,sizeof started,"{\"state\":\"preparing\",%s}",live_fields(repaired));
            pthread_t thread;
            int e=pthread_create(&thread,NULL,pair_worker,NULL);
            if (e) { pairing.running=false; pairing.state=4; pairing.error=e;(void)sf_live_end();helper_log("pairing failed (code %d)",e); }
            else pthread_detach(thread);
            pthread_mutex_unlock(&pair_lock);
            if (e) error_response(fd,500,"native_error");
            else response(fd,202,"application/json",started);
            return;
        }
        if ((pairing.state == 1 || pairing.state == 2 || pairing.state == 3) &&
            (pairing.user.id != user.id || pairing.user.slot != user.slot || pairing.user.account != user.account)) {
            pthread_mutex_unlock(&pair_lock); error_response(fd,409,"user_changed"); return;
        }
        char body[1024], fields[768]; user_json(&user,fields,sizeof fields);
        int state=pairing.state, error=pairing.error;
        if(state==2)snprintf(body,sizeof body,"{\"state\":\"ready\",\"pin\":\"%08u\",%s}",pairing.pin,fields);
        else snprintf(body,sizeof body,"{\"state\":\"%s\",%s}",state==3?"complete":"preparing",fields);
        pthread_mutex_unlock(&pair_lock);
        if (state==4 || state==5 || state==6 || state==0)
            error_response(fd,409,state==4?(error==-ESTALE?"user_changed":"native_error"):"expired");
        else response(fd,200,"application/json",body);
        return;
    }
    error_response(fd,404,"route");
}
/* The trust code, also in trust-code.txt beside helper.log, for a PS5 without a screen:
 * read it with a file or FTP app. Rewritten at each start and removed on a clean exit. */
static void trust_code_path(char path[300]) {
    char dir[256];
    helper_folder(dir);
    snprintf(path, 300, "%s/trust-code.txt", dir);
}
static void save_trust_code(void) {
    char dir[256], path[300], temporary[310], line[8];
    helper_folder(dir);
    trust_code_path(path);
    if (mkdir(dir, 0700) && errno != EEXIST) { helper_log("trust code file: no folder (errno %d)", errno); return; }
    snprintf(temporary, sizeof temporary, "%s.new", path);
    char code[7]; current_code(code);
    int length = snprintf(line, sizeof line, "%s\n", code);
    int fd = open(temporary, O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW, 0600);
    bool saved = fd >= 0 && write(fd, line, (size_t)length) == length && !fsync(fd);
    int error = errno;
    if (fd >= 0) close(fd);
    if (!saved || rename(temporary, path)) {
        if (saved) error = errno;
        unlink(temporary);
        helper_log("trust code file not saved (errno %d)", error);
    }
}
static int open_listener(void) {
    int server=socket(AF_INET,SOCK_STREAM,0);
    if(server<0)return -1;
    int yes=1; setsockopt(server,SOL_SOCKET,SO_REUSEADDR,&yes,sizeof yes);
    struct sockaddr_in address={.sin_family=AF_INET,.sin_port=htons(SF_PORT),.sin_addr={.s_addr=htonl(INADDR_ANY)}};
#if defined(SF_TEST) && !defined(SF_TEST_ANY)
    address.sin_addr.s_addr=htonl(INADDR_LOOPBACK);
#endif
    if(bind(server,(struct sockaddr *)&address,sizeof address) || listen(server,8)){int error=errno;close(server);errno=error;return -1;}
    return server;
}
int main(void) {
    signal(SIGPIPE,SIG_IGN);
    signal(SIGTERM,stop_signal);signal(SIGINT,stop_signal);
    int lang=notify_lang=language_index(sf_language());
    int server=open_listener();
    if(server<0){
        int error=errno;
        char failed[1024];
        fill(failed,sizeof failed,error==EADDRINUSE
            ? T("Orbit Play {version} did not start: its port is already in use. Stop the running Orbit Play helper or fully restart the PS5, reload the jailbreak, then run this helper. Reinstalling does not stop the old helper.")
            : T("Orbit Play {version} could not start its network service."),"{version}",SF_VERSION);
        sf_notify(failed);
        return 1;
    }
    if(sf_name_process())sf_notify(T("Orbit Play could not label its process. Restart the PS5 before replacing the helper."));
    new_code();
    char message[768],trust_line[256],local_address[16];
    int address_ok=!sf_local_address(local_address);
    fill(trust_line,sizeof trust_line,T("Trust this computer with code {code}"),"{code}",trust_code);
    snprintf(message,sizeof message,"Orbit Play " SF_VERSION "\n%s\nPS5 IP: %s\n%s",trust_line,
             address_ok?local_address:T("check PS5 network settings"),T("Open Orbit Play on your computer to connect."));
    /* The launcher's setup may move an old state folder into place first; the code file goes in it. */
    sf_install_launcher();
    save_trust_code();
    char firmware[8];sf_firmware(firmware);
    /* A start with no "stopped" line before it: the helper was ended without a clean exit, as a PS5 restart does. */
    helper_log("started " SF_VERSION " on firmware %s",firmware);
    sf_notify(message);
    if(link_saved()){
        char dir[256],marker[300];sf_link_directory(dir);link_marker(marker);
        if(!access(marker,F_OK)){
            /* Set the saved setup aside, so no later call starts the same engine again. */
            char saved[300],aside[310];snprintf(saved,sizeof saved,"%s/orbit-link.json",dir);snprintf(aside,sizeof aside,"%s.stopped",saved);
            rename(saved,aside);unlink(marker);
            helper_log("play away from home left off: the helper ended while it last started");
            sf_notify(T("Orbit Play: play away from home stopped the helper when it last started, so it is off. Turn it on again in Orbit Play at home."));
        }
        else{
            link_guard_begin();
            if(orbit_link_start(dir)){helper_log("play away from home could not start");sf_notify(T("Orbit Play could not start play away from home."));}
            else helper_log("play away from home started");
        }
    }
    while(!stopping){
        live_tick();
        link_guard_tick();
        struct pollfd listener={.fd=server,.events=POLLIN};
        int ready=poll(&listener,1,250);
        if(ready<0&&errno==EINTR)continue;
        if(!ready)continue;
        struct sockaddr_in peer; socklen_t len=sizeof peer;
        int fd=ready>0?accept(server,(struct sockaddr *)&peer,&len):-1;
        if(fd<0&&ready>0&&(errno==EINTR||errno==EAGAIN||errno==EWOULDBLOCK||errno==ECONNABORTED))continue;
        if(fd<0){
            /* A network change can leave the listening socket unusable; open it again. */
            helper_log("listening socket failed (%s, errno %d); reopening",ready<0?"poll":"accept",errno);
            close(server);
            while(!stopping&&(server=open_listener())<0){live_tick();link_guard_tick();sleep(1);}
            if(server>=0)helper_log("listening again");
            continue;
        }
        struct timeval timeout={.tv_sec=4};
        setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof timeout);
        handle(fd,&peer);
        close(fd);
    }
    pthread_mutex_lock(&pair_lock);pairing.cancel=true;pthread_mutex_unlock(&pair_lock);
    for(;;){pthread_mutex_lock(&pair_lock);bool running=pairing.running;pthread_mutex_unlock(&pair_lock);if(!running)break;usleep(10000);}
    /* The code dies with this helper; removed while it still holds the port, so a helper
     * started next can't have saved its own code yet. */
    char code_file[300];trust_code_path(code_file);unlink(code_file);
    int unrestored=sf_live_end();close(server);
    helper_log("stopped%s",unrestored?" (settings not restored)":"");
    /* A clean exit is not a crash: let Orbit Link start at the next launch. */
    char marker[300];link_marker(marker);unlink(marker);
    return 0;
}
