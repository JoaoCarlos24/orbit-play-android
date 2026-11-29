/* SPDX-License-Identifier: GPL-3.0-or-later
 * The games and apps installed on the console, for starting a stream in one.
 * Read-only: folder names and each title's param file. Nothing here is specific
 * to a firmware; the folders are those Orbit Store's Library reads. */
#include "games.h"
#include <dirent.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

/* Orbit Play's own home-screen icon opens its page; it is not something to play. */
#define OWN_TITLE "ORPL00001"
static const char *const app_roots[] = {"/user/app", "/mnt/ext0/user/app", "/mnt/ext0/ps5/user/app",
                                        "/mnt/ext1/user/app", "/mnt/ext1/ps5/user/app"};
static const char *const meta_roots[] = {"/user/appmeta", "/user/appmeta/external"};
#define COUNT(a) (sizeof(a) / sizeof *(a))

int sf_title_id(const char *s) {
    for (int i = 0; i < 9; i++)
        if (i < 4 ? s[i] < 'A' || s[i] > 'Z' : s[i] < '0' || s[i] > '9') return 0;
    return !s[9];
}

/* Just enough JSON for param.json: skip any value, find a member of an object,
 * decode a string. Depth and length are bounded by the caller's buffer. */
static const char *blank(const char *p, const char *e) {
    while (p < e && (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r')) p++;
    return p;
}
static const char *string_end(const char *p, const char *e) {
    if (!p || p >= e || *p != '"') return NULL;
    for (p++; p < e; p++) {
        if (*p == '\\') { if (++p >= e) return NULL; }
        else if (*p == '"') return p + 1;
    }
    return NULL;
}
static const char *value_end(const char *p, const char *e, int depth) {
    p = blank(p, e);
    if (p >= e || depth > 24) return NULL;
    if (*p == '"') return string_end(p, e);
    if (*p == '{' || *p == '[') {
        int object = *p == '{';
        char close = object ? '}' : ']';
        p = blank(p + 1, e);
        if (p < e && *p == close) return p + 1;
        for (;;) {
            if (object) {
                p = string_end(blank(p, e), e);
                if (!p) return NULL;
                p = blank(p, e);
                if (p >= e || *p != ':') return NULL;
                p++;
            }
            p = value_end(p, e, depth + 1);
            if (!p) return NULL;
            p = blank(p, e);
            if (p >= e) return NULL;
            if (*p == close) return p + 1;
            if (*p != ',') return NULL;
            p++;
        }
    }
    const char *start = p;
    while (p < e && *p != ',' && *p != '}' && *p != ']' && *p != ' ' && *p != '\t' && *p != '\n' && *p != '\r') p++;
    return p > start ? p : NULL;
}
/* The value of an object's member; the names looked for hold no escapes. */
static const char *member(const char *p, const char *e, const char *name) {
    size_t n = strlen(name);
    if (!p) return NULL;
    p = blank(p, e);
    if (p >= e || *p != '{') return NULL;
    p = blank(p + 1, e);
    if (p < e && *p == '}') return NULL;
    for (;;) {
        const char *key = blank(p, e), *key_end = string_end(key, e);
        if (!key_end) return NULL;
        p = blank(key_end, e);
        if (p >= e || *p != ':') return NULL;
        p = blank(p + 1, e);
        if ((size_t)(key_end - key) == n + 2 && !memcmp(key + 1, name, n)) return p;
        p = value_end(p, e, 1);
        if (!p) return NULL;
        p = blank(p, e);
        if (p >= e || *p != ',') return NULL;
        p++;
    }
}
static int hex4(const char *p, unsigned *out) {
    unsigned v = 0;
    for (int i = 0; i < 4; i++) {
        char c = p[i];
        int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (d < 0) return -1;
        v = v * 16 + (unsigned)d;
    }
    *out = v;
    return 0;
}
/* A JSON string decoded to UTF-8; what does not fit is left out. */
static int string_value(const char *p, const char *e, char *out, size_t cap) {
    const char *end = string_end(p, e);
    size_t n = 0;
    if (!end || !cap) return -1;
    end--;
    for (p++; p < end && n + 4 < cap; p++) {
        unsigned code;
        if (*p != '\\') { out[n++] = *p; continue; }
        p++;
        if (*p == 'u') {
            if (end - p < 5 || hex4(p + 1, &code)) return -1;
            p += 4;
            if (code >= 0xd800 && code < 0xdc00) {
                unsigned low = 0;
                if (end - p >= 7 && p[1] == '\\' && p[2] == 'u' && !hex4(p + 3, &low) && low >= 0xdc00 && low < 0xe000) {
                    code = 0x10000 + ((code - 0xd800) << 10) + (low - 0xdc00);
                    p += 6;
                } else code = 0xfffd;
            } else if (code >= 0xdc00 && code < 0xe000) code = 0xfffd;
        } else code = *p == 'n' ? '\n' : *p == 't' ? '\t' : *p == 'r' ? '\r' : *p == 'b' ? '\b' : *p == 'f' ? '\f' : (unsigned char)*p;
        if (code < 0x80) out[n++] = (char)code;
        else if (code < 0x800) { out[n++] = (char)(0xc0 | code >> 6); out[n++] = (char)(0x80 | (code & 63)); }
        else if (code < 0x10000) { out[n++] = (char)(0xe0 | code >> 12); out[n++] = (char)(0x80 | (code >> 6 & 63)); out[n++] = (char)(0x80 | (code & 63)); }
        else { out[n++] = (char)(0xf0 | code >> 18); out[n++] = (char)(0x80 | (code >> 12 & 63)); out[n++] = (char)(0x80 | (code >> 6 & 63)); out[n++] = (char)(0x80 | (code & 63)); }
    }
    out[n] = 0;
    return 0;
}
/* The default language's titleName from a PS5 param.json. */
static int json_title(const char *d, size_t n, char *out, size_t cap) {
    const char *e = d + n, *names = member(d, e, "localizedParameters"), *language, *title = NULL;
    char name[24];
    if (!names) return 0;
    language = member(names, e, "defaultLanguage");
    if (language && !string_value(language, e, name, sizeof name) && *name && !strpbrk(name, "\"\\"))
        title = member(member(names, e, name), e, "titleName");
    if (!title) title = member(member(names, e, "en-US"), e, "titleName");
    return title && !string_value(title, e, out, cap) && *out;
}
static unsigned le16(const unsigned char *p) { return p[0] | (unsigned)p[1] << 8; }
static uint32_t le32(const unsigned char *p) {
    return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}
/* TITLE from a PS4 param.sfo. */
static int sfo_title(const unsigned char *d, size_t n, char *out, size_t cap) {
    if (n < 20 || memcmp(d, "\0PSF", 4)) return 0;
    size_t keys = le32(d + 8), data = le32(d + 12), count = le32(d + 16);
    if (keys > n || data > n || count > (n - 20) / 16) return 0;
    for (size_t i = 0; i < count; i++) {
        const unsigned char *entry = d + 20 + i * 16;
        size_t key = keys + le16(entry), length = le32(entry + 4), at = data + (size_t)le32(entry + 12);
        if (le16(entry + 2) != 0x0204 || key >= n || !memchr(d + key, 0, n - key) ||
            strcmp((const char *)d + key, "TITLE") || at > n || length > n - at) continue;
        size_t used = strnlen((const char *)d + at, length);
        if (used >= cap) used = cap - 1;
        memcpy(out, d + at, used);
        out[used] = 0;
        return *out != 0;
    }
    return 0;
}
/* A name from the console as one line of valid UTF-8: control characters become
 * spaces, and it ends before a character that is cut short or is not UTF-8. */
static void clean_name(char *s) {
    size_t n = 0, good = 0;
    while (s[n]) {
        unsigned char c = (unsigned char)s[n];
        size_t more = c < 0x80 ? 0 : c >= 0xc2 && c < 0xe0 ? 1 : c >= 0xe0 && c < 0xf0 ? 2 : c >= 0xf0 && c < 0xf5 ? 3 : 4;
        if (more == 4) break;
        size_t i = 1;
        while (i <= more && ((unsigned char)s[n + i] & 0xc0) == 0x80) i++;
        if (i <= more) break;
        if (more == 2 && ((c == 0xe0 && (unsigned char)s[n + 1] < 0xa0) || (c == 0xed && (unsigned char)s[n + 1] >= 0xa0))) break;
        if (more == 3 && ((c == 0xf0 && (unsigned char)s[n + 1] < 0x90) || (c == 0xf4 && (unsigned char)s[n + 1] >= 0x90))) break;
        if (c < 32 || c == 127) s[n] = ' ';
        n += more + 1;
        good = n;
    }
    while (good && s[good - 1] == ' ') good--;
    s[good] = 0;
    char *start = s;
    while (*start == ' ') start++;
    memmove(s, start, strlen(start) + 1);
}
/* A whole small file, or -1. */
static int read_small(const char *path, unsigned char *out, size_t cap, size_t *size) {
    int fd = open(path, O_RDONLY);
    struct stat st;
    if (fd < 0) return -1;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size <= 0 || (size_t)st.st_size > cap) { close(fd); return -1; }
    size_t used = 0;
    ssize_t n;
    while (used < (size_t)st.st_size && (n = read(fd, out + used, (size_t)st.st_size - used)) > 0) used += (size_t)n;
    close(fd);
    *size = used;
    return used == (size_t)st.st_size ? 0 : -1;
}
/* The title's name and platform from its param file, wherever the console keeps one. */
static void read_title(const char *root, const char *id, struct sf_game *game, unsigned char *scratch, size_t cap) {
    char path[512];
    for (size_t folder = 0; folder < COUNT(meta_roots) + COUNT(app_roots); folder++)
        for (int ps5 = 1; ps5 >= 0; ps5--) {
            size_t size = 0;
            if (folder < COUNT(meta_roots)) snprintf(path, sizeof path, "%s%s/%s/%s", root, meta_roots[folder], id, ps5 ? "param.json" : "param.sfo");
            else snprintf(path, sizeof path, "%s%s/%s/sce_sys/%s", root, app_roots[folder - COUNT(meta_roots)], id, ps5 ? "param.json" : "param.sfo");
            if (read_small(path, scratch, cap, &size)) continue;
            game->name[0] = 0;
            int found = ps5 ? json_title((const char *)scratch, size, game->name, sizeof game->name)
                            : sfo_title(scratch, size, game->name, sizeof game->name);
            clean_name(game->name);
            if (found && game->name[0]) { game->platform = ps5 ? '5' : '4'; return; }
        }
    game->name[0] = 0;
}
int sf_games_scan(const char *root, struct sf_game *out, int cap) {
    static unsigned char scratch[256 * 1024];
    int count = 0;
    for (size_t folder = 0; folder < COUNT(app_roots) + COUNT(meta_roots); folder++) {
        int installed = folder < COUNT(app_roots);
        char path[512];
        snprintf(path, sizeof path, "%s%s", root, installed ? app_roots[folder] : meta_roots[folder - COUNT(app_roots)]);
        DIR *dir = opendir(path);
        if (!dir) continue;
        struct dirent *entry;
        while (count < cap && (entry = readdir(dir))) {
            const char *id = entry->d_name;
            struct stat st;
            char item[800];
            int listed = 0;
            if (strlen(id) != 9 || !sf_title_id(id) || !strcmp(id, OWN_TITLE)) continue;
            for (int i = 0; i < count && !listed; i++) listed = !strcmp(out[i].id, id);
            snprintf(item, sizeof item, "%s/%s", path, id);
            if (listed || stat(item, &st) || !S_ISDIR(st.st_mode)) continue;
            struct sf_game *game = &out[count];
            memcpy(game->id, id, 10);
            game->platform = !strncmp(id, "PPSA", 4) ? '5' : !strncmp(id, "CUSA", 4) ? '4' : '?';
            read_title(root, id, game, scratch, sizeof scratch);
            /* An app-information folder alone, without a name, is not a game to offer. */
            if (!installed && !game->name[0]) continue;
            if (!game->name[0]) memcpy(game->name, id, 10);
            count++;
        }
        closedir(dir);
    }
    return count;
}
int sf_games_json(const struct sf_game *games, int count, char *out, size_t cap) {
    size_t n = 0;
    int w = snprintf(out, cap, "{\"games\":[");
    if (w < 0 || (size_t)w >= cap) return -1;
    n = (size_t)w;
    for (int i = 0; i < count; i++) {
        char name[sizeof games[i].name * 6 + 1];
        size_t used = 0;
        for (const char *p = games[i].name; *p; p++) {
            unsigned char c = (unsigned char)*p;
            if (c == '"' || c == '\\' || c < 32) used += (size_t)snprintf(name + used, sizeof name - used, "\\u%04x", c);
            else name[used++] = (char)c;
        }
        name[used] = 0;
        w = snprintf(out + n, cap - n, "%s{\"id\":\"%s\",\"name\":\"%s\",\"platform\":\"%s\"}", i ? "," : "", games[i].id, name,
                     games[i].platform == '5' ? "ps5" : games[i].platform == '4' ? "ps4" : "unknown");
        if (w < 0 || (size_t)w >= cap - n) return -1;
        n += (size_t)w;
    }
    w = snprintf(out + n, cap - n, "]}");
    if (w < 0 || (size_t)w >= cap - n) return -1;
    return (int)(n + (size_t)w);
}
