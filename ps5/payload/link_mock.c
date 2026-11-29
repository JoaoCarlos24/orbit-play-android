/* Fixture only: never linked into the PS5 payload. Stands in for Orbit Link
 * (link/crates/link-ps5) and records the fields of each call. */
#include "link.h"
#include <pthread.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static bool started, configured;
static char network[64];
int orbit_link_start(const char *data_dir) {
    (void)data_dir;
    if (getenv("SF_TEST_LINK_FAIL")) return -1;
    pthread_mutex_lock(&lock);
    if (!started) {
        started = true;
        const char *root = getenv("SF_TEST_ROOT"); char path[1024];
        snprintf(path, sizeof path, "%s/link-started", root ? root : ".");
        FILE *file = fopen(path, "w"); if (file) fclose(file);
    }
    pthread_mutex_unlock(&lock);
    return 0;
}
static void record(const char *action, const char *const *fields, size_t pairs) {
    const char *root = getenv("SF_TEST_ROOT"); char path[1024];
    if (!root) return;
    snprintf(path, sizeof path, "%s/link-call", root);
    FILE *file = fopen(path, "w"); if (!file) return;
    fprintf(file, "%s\n", action);
    for (size_t i = 0; i < pairs; i++) fprintf(file, "%s=%s\n", fields[2 * i], fields[2 * i + 1]);
    fclose(file);
}
static const char *field(const char *const *fields, size_t pairs, const char *name) {
    for (size_t i = 0; i < pairs; i++) if (!strcmp(fields[2 * i], name)) return fields[2 * i + 1];
    return "";
}
char *orbit_link_call(const char *action, const char *const *fields, size_t pairs) {
    char answer[512];
    /* SF_TEST_LINK_SLOW=N: setup and invitations wait N seconds, like a slow or unreachable server. */
    const char *slow = getenv("SF_TEST_LINK_SLOW");
    if (slow && (!strcmp(action, "setup") || !strcmp(action, "invite"))) sleep((unsigned)atoi(slow));
    pthread_mutex_lock(&lock);
    if (!started) { pthread_mutex_unlock(&lock); return NULL; }
    record(action, fields, pairs);
    if (!strcmp(action, "status")) {
        if (configured)
            snprintf(answer, sizeof answer, "{\"configured\":true,\"device\":{\"address\":\"100.64.0.1\",\"name\":\"PS5\",\"network\":\"%s\"},"
                     "\"kind\":\"ps5\",\"peers\":[],\"public_server\":\"https://link.example.test\",\"version\":\"test\"}", network);
        else
            snprintf(answer, sizeof answer, "{\"configured\":false,\"kind\":\"ps5\",\"public_server\":\"https://link.example.test\",\"version\":\"test\"}");
    } else if (!strcmp(action, "setup")) {
        if (configured) snprintf(answer, sizeof answer, "{\"error\":\"This device is already in a network. Leave it first.\",\"ok\":false}");
        else {
            const char *name = field(fields, pairs, "create");
            snprintf(network, sizeof network, "%s", *name ? name : "Joined");
            configured = true;
            snprintf(answer, sizeof answer, "{\"message\":\"Joined %s as PS5 (100.64.0.1).\",\"ok\":true}", network);
        }
    } else if (!strcmp(action, "invite") || !strcmp(action, "leave") || !strcmp(action, "restart")) {
        if (!configured) snprintf(answer, sizeof answer, "{\"error\":\"Orbit Link is not set up yet.\",\"ok\":false}");
        else if (!strcmp(action, "invite")) snprintf(answer, sizeof answer, "{\"code\":\"ABCD-EFGH\",\"expires_in\":600,\"message\":\"Enter this code on the new device.\",\"ok\":true}");
        else {
            if (!strcmp(action, "leave")) configured = false;
            snprintf(answer, sizeof answer, "{\"message\":\"Done.\",\"ok\":true}");
        }
    } else snprintf(answer, sizeof answer, "{\"error\":\"Unknown action.\",\"ok\":false}");
    pthread_mutex_unlock(&lock);
    return strdup(answer);
}
void orbit_link_free(char *answer) { free(answer); }
int orbit_link_is_tunnel(unsigned short port) { (void)port; return getenv("SF_TEST_LINK_TUNNEL") != NULL; }
