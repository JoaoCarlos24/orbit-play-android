/* SPDX-License-Identifier: GPL-3.0-or-later
 * Registry mapping and Remote Play API references: OffAct, LinkDev and
 * ActRemoteLink. Preparation writes are routed through the selected-user transaction. */
#include "platform.h"
#include "preparation.h"
#include "install.h"
#include <arpa/inet.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <errno.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>
#include <ps5/kernel.h>

int sceUserServiceGetForegroundUser(int *);
int sceUserServiceGetLoginUserIdList(int *);
int sceUserServiceInitialize(void *);
int sceRegMgrGetInt(int, int *);
int sceRegMgrGetBin(int, void *, size_t);
int sceRegMgrGetStr(int, char *, size_t);
int sceRemoteplayInitialize(void *, size_t);
int sceRemoteplayGeneratePinCode(uint32_t *);
int sceRemoteplayConfirmDeviceRegist(int *, int *);
int sceRemoteplayNotifyPinCodeError(int);
int sceKernelSendNotificationRequest(int, void *, size_t, int);
int sceNetCtlInit(void);
int sceNetCtlGetInfo(int, void *);

int sf_name_process(void) {
    /* The ELF loader uses thr_set_name with id -1 to set the process name. */
    return (int)syscall(SYS_thr_set_name, -1L, "orbit-play.elf");
}

void sf_link_directory(char path[256]) { snprintf(path, 256, "/data/orbit-play/link"); }

int sf_local_address(char address[16]) {
    static int initialized;
    if(!initialized) {sceNetCtlInit();initialized=1;}
    /* NetCtl info 14 is the active IPv4 address. An oversized, aligned union
     * accommodates the SDK's info ABI; no packet or internet request is sent. */
    union { char address[16]; uint64_t alignment; unsigned char storage[512]; } info={0};
    address[0]=0;
    if(sceNetCtlGetInfo(14,&info) || !memchr(info.address,0,16))return -1;
    struct in_addr ip;
    if(inet_pton(AF_INET,info.address,&ip)!=1)return -1;
    uint32_t n=ntohl(ip.s_addr);
    if((n>>24)!=10 && (n>>20)!=0xac1 && (n>>16)!=0xc0a8)return -1;
    return inet_ntop(AF_INET,&ip,address,16)?0:-1;
}

static void user_service(void) {
    static int initialized;
    if (!initialized) { sceUserServiceInitialize(NULL); initialized = 1; }
}
/* Completes u from the registry slot of the user u->id. */
static int user_record(struct sf_user *u) {
    int err;
    for (int i = 0; i < 16; i++) {
        int id = 0;
        if (!sceRegMgrGetInt(125829376 + i * 65536, &id) && id == u->id) {
            u->slot = i + 1;
            if ((err = sceRegMgrGetBin(125830400 + i * 65536, &u->account, 8))) return err;
            if ((err = sceRegMgrGetStr(125829632 + i * 65536, u->name, sizeof u->name))) return err;
            u->name[sizeof u->name - 1] = 0;
            int global = 0, local = 0;
            if ((err = sceRegMgrGetInt(1098973184, &global))) return err;
            if ((err = sceRegMgrGetInt(125859841 + i * 65536, &local))) return err;
            u->enabled = global == 1 && local == 1;
            return 0;
        }
    }
    return -1;
}
int sf_user(struct sf_user *u) {
    user_service();
    memset(u, 0, sizeof(*u));
    int err = sceUserServiceGetForegroundUser(&u->id);
    return err ? err : user_record(u);
}
int sf_logged_in_user(int id, struct sf_user *u) {
    user_service();
    memset(u, 0, sizeof(*u));
    /* SceUserServiceLoginUserIdList holds four IDs, -1 when unused; the larger
     * buffer leaves room should a firmware list more. */
    int list[16];
    memset(list, 0xff, sizeof list);
    int err = sceUserServiceGetLoginUserIdList(list);
    if (err) return err;
    for (int i = 0; i < 16; i++)
        if (list[i] == id && id > 0) { u->id = id; return user_record(u); }
    return -ENOENT;
}
int sf_pair_init(void) {
    static int ready;
    if (ready) return 0;
    int result = sceRemoteplayInitialize(NULL, 0);
    if (!result) ready = 1;
    return result;
}
int sf_pair_generate(uint32_t *pin) { return sceRemoteplayGeneratePinCode(pin); }
int sf_pair_confirm(int *state, int *error) { return sceRemoteplayConfirmDeviceRegist(state, error); }
void sf_pair_cancel(void) { sceRemoteplayNotifyPinCodeError(1); }
void sf_notify(const char *text) {
    struct { char padding[45]; char message[3075]; } req = {0};
    snprintf(req.message, sizeof req.message, "%s", text);
    sceKernelSendNotificationRequest(0, &req, sizeof req, 0);
}
void sf_firmware(char version[8]) {
    uint32_t value = kernel_get_fw_version();
    snprintf(version, 8, "%x.%02x", (unsigned)(value >> 24) & 0xff, (unsigned)(value >> 16) & 0xff);
}

/* Starting a game and turning the console off are SystemService exports, found by
 * name when first needed: no firmware layout is involved. */
static void *system_service(void) {
    static void *module;
    static int tried;
    if (!tried) { tried = 1; module = dlopen("libSceSystemService.sprx", RTLD_NOW | RTLD_LOCAL); }
    return module;
}
const char *sf_games_root(void) { return ""; }
/* The launch parameters as etaHEN's public launcher declares them. */
struct launch_parameters { uint32_t size; int32_t user; uint32_t options; uint64_t crash; uint64_t flags; };
_Static_assert(sizeof(struct launch_parameters) == 32, "launch ABI");
int sf_game_launch(const char *title, int user) {
    void *module = system_service();
    int (*launch)(const char *, const char **, struct launch_parameters *) =
        module ? (int (*)(const char *, const char **, struct launch_parameters *))dlsym(module, "sceLncUtilLaunchApp") : NULL;
    if (!launch) return -ENOSYS;
    struct launch_parameters parameters = {.size = sizeof parameters, .user = user};
    /* An app ID when it starts; the console's error is negative. */
    int result = launch(title, NULL, &parameters);
    return result < 0 ? result : 0;
}
/* SCE_SYSTEM_SERVICE_PARAM_ID_LANG (1), with its values mapped as Orbit Store maps them. */
const char *sf_language(void) {
    void *module = system_service();
    int (*parameter)(int, int *) = module ? (int (*)(int, int *))dlsym(module, "sceSystemServiceParamGetInt") : NULL;
    int value = 1;
    if (!parameter || parameter(1, &value)) return "en";
    switch (value) {
    case 0: return "ja";
    case 2: case 22: return "fr";
    case 3: case 20: return "es";
    case 4: return "de";
    case 5: return "it";
    case 6: return "nl";
    case 7: return "pt-PT";
    case 8: return "ru";
    case 9: return "ko";
    case 10: return "zh-Hant";
    case 11: return "zh-Hans";
    case 12: return "fi";
    case 13: return "sv";
    case 14: return "da";
    case 15: return "nb";
    case 16: return "pl";
    case 17: return "pt-BR";
    case 19: return "tr";
    case 21: return "ar";
    case 23: return "cs";
    case 24: return "hu";
    case 25: return "el";
    case 26: return "ro";
    case 29: return "id";
    case 30: return "uk";
    default: return "en";
    }
}
int sf_power_off(void) {
    void *module = system_service();
    int (*shutdown)(int) = module ? (int (*)(int))dlsym(module, "sceShellCoreUtilRequestShutdown") : NULL;
    if (!shutdown) return -ENOSYS;
    /* As Orbit Store turns the console off when its downloads are done. */
    int result = shutdown(2);
    return result < 0 ? result : 0;
}

/* Launcher records and account-setup backups. Builds before 0.2.0 kept them in
 * /data/smoothflow: move that folder once so a pending recovery backup stays
 * visible. Never merge into or replace an existing folder. renameat is the
 * errno-normalized syscall wrapper (link/ps5/platform/syscalls.S); a failed move opens nothing. */
static int state_directory(void) {
    int fd = open("/data/orbit-play", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (fd >= 0) return fd;
    int legacy = open("/data/smoothflow", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
    if (legacy >= 0) {
        close(legacy);
        if (renameat(AT_FDCWD, "/data/smoothflow", AT_FDCWD, "/data/orbit-play")) return -1;
    } else if (mkdir("/data/orbit-play", 0700) && errno != EEXIST) return -1;
    return open("/data/orbit-play", O_RDONLY | O_DIRECTORY | O_NOFOLLOW);
}

void sf_install_launcher(void) {
    int fd = state_directory();
    if (fd >= 0) {
        if (orbit_play_launcher_ensure(fd)<0)
            sf_notify("Orbit Play is running. Home-screen icon could not be registered.");
        close(fd);
    } else sf_notify("Orbit Play is running, but its console storage folder could not be opened.");
}

int sceRegMgrSetInt(int, int);
int sceRegMgrSetBin(int, const void *, size_t);
int sceRegMgrSetStr(int, const char *, size_t);
int sf_registry(int writing,int key,int type,void *value,size_t size) {
    if(type==0) { int n=0,e; if(writing){memcpy(&n,value,4);return sceRegMgrSetInt(key,n);} e=sceRegMgrGetInt(key,&n);memcpy(value,&n,4);return e; }
    if(type==1)return writing?sceRegMgrSetBin(key,value,size):sceRegMgrGetBin(key,value,size);
    return writing?sceRegMgrSetStr(key,value,size):sceRegMgrGetStr(key,value,size);
}
int sf_home_directory(int user) {
    int root=open("/system_data/priv/home",O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
    if(root<0)return -1;
    char name[32];snprintf(name,sizeof name,"%x",(unsigned)user);
    int fd=openat(root,name,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);close(root);return fd;
}
int sf_backup_directory(void) { return state_directory(); }
