/* Fixture only: never linked into the PS5 payload. Disk-backed for crash tests. */
#include "platform.h"
#include "preparation.h"
#include "live.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
static const char *root(void) { const char *p=getenv("SF_TEST_ROOT");return p?p:"/nonexistent-orbit-play-fixture"; }
int sf_registry(int writing,int key,int type,void *value,size_t size) {
    (void)type;char path[1024];snprintf(path,sizeof path,"%s/key-%d",root(),key);
    int slot=getenv("SF_TEST_SLOT")?atoi(getenv("SF_TEST_SLOT")):2;
    const char *missing=getenv("SF_TEST_MISSING_KEY");
    if(missing && key==atoi(missing)+(slot-1)*65536)return (int)0x800d0203u;
    const char *read_error=getenv("SF_TEST_READ_ERROR_KEY");
    if(!writing && read_error && key==atoi(read_error)+(slot-1)*65536)return -77;
    if(writing) {
        static int writes;
        const char *ignored=getenv("SF_TEST_IGNORED_WRITE_KEY");
        if(ignored && key==atoi(ignored)+(slot-1)*65536)return 0;
        const char *fail=getenv("SF_TEST_FAIL_WRITE");
        writes++;
        if(fail && writes==atoi(fail))return -77;
        int fd=open(path,O_WRONLY|O_CREAT|O_TRUNC,0600);if(fd<0)return -1;
        int e=write(fd,value,size)==(ssize_t)size?0:-1;fsync(fd);close(fd);
        const char *crash=getenv("SF_TEST_CRASH_WRITE");if(crash && writes==atoi(crash))_exit(86);
        const char *crash_key=getenv("SF_TEST_CRASH_WRITE_KEY");
        if(crash_key && key==atoi(crash_key)+(slot-1)*65536)_exit(86);
        return e;
    }
    int fd=open(path,O_RDONLY);if(fd>=0){int e=read(fd,value,size)==(ssize_t)size?0:-1;close(fd);return e;}
    memset(value,0,size);
    if(key==125830400+(slot-1)*65536 && !getenv("SF_TEST_UNACTIVATED")) {
        uint64_t id=0x1234567890abcdefULL;memcpy(value,&id,8);
    }
    if(key==125859841+(slot-1)*65536 || key==1098973184) {int enabled=1;memcpy(value,&enabled,4);}
    return 0;
}
int sf_user(struct sf_user *u) {
    memset(u,0,sizeof *u);u->id=42;u->slot=getenv("SF_TEST_SLOT")?atoi(getenv("SF_TEST_SLOT")):2;
    if(getenv("SF_TEST_INACTIVE"))return -1;
    char path[1024];snprintf(path,sizeof path,"%s/switch-user",root());if(!access(path,F_OK))u->id=43;
    sf_registry(0,125830400+(u->slot-1)*65536,1,&u->account,8);
    int global=0,local=0;sf_registry(0,1098973184,0,&global,4);sf_registry(0,125859841+(u->slot-1)*65536,0,&local,4);
    u->enabled=global==1&&local==1;strcpy(u->name,"Local player");return 0;
}
/* User 42 stays logged in until logout-user exists; switch-user logs in 43 and brings it to the front. */
int sf_logged_in_user(int id,struct sf_user *u) {
    char logout[1024],other[1024];
    snprintf(logout,sizeof logout,"%s/logout-user",root());snprintf(other,sizeof other,"%s/switch-user",root());
    int logged_in=(id==42&&access(logout,F_OK))||(id==43&&!access(other,F_OK));
    if(getenv("SF_TEST_INACTIVE")||!logged_in){memset(u,0,sizeof *u);return -ENOENT;}
    int e=sf_user(u);u->id=id;return e;
}
int sf_home_directory(int user) {
    char path[1024];snprintf(path,sizeof path,"%s/home-%x",root(),user);
    mkdir(path,0700);return open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
}
int sf_backup_directory(void) { return open(root(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW); }
int sf_pair_init(void) {
    if(getenv("SF_TEST_HOLD_INIT")) {
        char path[1024];snprintf(path,sizeof path,"%s/init-entered",root());
        int fd=open(path,O_WRONLY|O_CREAT,0600);if(fd>=0)close(fd);
        snprintf(path,sizeof path,"%s/init-release",root());
        for(int i=0;i<300&&access(path,F_OK);i++)usleep(10000);
    }
    const char *e=getenv("SF_TEST_NATIVE_ERROR");return e?atoi(e):0;
}
int sf_pair_generate(uint32_t *pin) {
    char path[1024];snprintf(path,sizeof path,"%s/pair-generated",root());
    int fd=open(path,O_WRONLY|O_CREAT,0600);if(fd>=0)close(fd);
    *pin=12345678;return 0;
}
int sf_pair_confirm(int *state,int *error) {
    *state=0;*error=0;
    const char *fail=getenv("SF_TEST_CONFIRM_ERROR");
    if(fail) {
        char path[1024];snprintf(path,sizeof path,"%s/confirm-entered",root());
        int fd=open(path,O_WRONLY|O_CREAT,0600);if(fd>=0)close(fd);
        snprintf(path,sizeof path,"%s/confirm-release",root());
        for(int i=0;i<300&&access(path,F_OK);i++)usleep(10000);
        *state=getenv("SF_TEST_CONFIRM_STATE")?atoi(getenv("SF_TEST_CONFIRM_STATE")):3;*error=atoi(fail);
    }
    return getenv("SF_TEST_CONFIRM_RETURN_ERROR")?atoi(getenv("SF_TEST_CONFIRM_RETURN_ERROR")):0;
}
void sf_pair_cancel(void) {}
int sf_name_process(void) { return 0; }
void sf_notify(const char *text) { puts(text);fflush(stdout); }
void sf_install_launcher(void) {}
int sf_local_address(char address[16]) {
    if(getenv("SF_TEST_NO_ADDRESS")){address[0]=0;return -1;}
    const char *fixture=getenv("SF_TEST_ADDRESS");
    snprintf(address,16,"%s",fixture?fixture:"10.0.0.42");return 0;
}
void sf_link_directory(char path[256]) { snprintf(path,256,"%s/link",root()); }
const char *sf_games_root(void) { return root(); }
int sf_game_launch(const char *title,int user) {
    const char *fail=getenv("SF_TEST_GAME_ERROR");if(fail)return atoi(fail);
    char path[1024];snprintf(path,sizeof path,"%s/game-launched",root());
    FILE *f=fopen(path,"a");if(f){fprintf(f,"%s %d\n",title,user);fclose(f);}
    return 0;
}
const char *sf_language(void) { const char *fixture=getenv("SF_TEST_LANGUAGE");return fixture?fixture:"en"; }
int sf_power_off(void) {
    const char *fail=getenv("SF_TEST_POWER_ERROR");if(fail)return atoi(fail);
    char path[1024];snprintf(path,sizeof path,"%s/power-off",root());
    int fd=open(path,O_WRONLY|O_CREAT,0600);if(fd>=0)close(fd);
    return 0;
}
void sf_firmware(char version[8]) {
    const char *fixture=getenv("SF_TEST_FIRMWARE");
    snprintf(version,8,"%s",fixture?fixture:"13.60");
}
static int live_owned,live_error;
static struct sf_user live_user;
static void live_marker(const char *name) {
    char path[1024];snprintf(path,sizeof path,"%s/%s",root(),name);
    int fd=open(path,O_WRONLY|O_CREAT|O_TRUNC,0600);if(fd>=0)close(fd);
}
int sf_live_pending(void){return live_owned;}
int sf_live_error(void){return live_error;}
int sf_live_step(void){return live_error?9:live_owned?6:0;}
int sf_live_mode(void){return !live_owned?0:getenv("SF_TEST_LIVE_PERMISSION_ONLY")?2:1;}
int sf_live_begin(const struct sf_user *u) {
    if(live_owned)return -EBUSY;
    /* Untested firmware/layout: refused before any write. */
    if(getenv("SF_TEST_LIVE_UNSUPPORTED"))return live_error=-ENOTSUP;
    if(getenv("SF_TEST_LIVE_FAIL"))return live_error=-EIO;
    live_user=*u;live_owned=1;live_error=0;live_marker("live-begun");return 0;
}
int sf_live_check(void) {
    struct sf_user now;
    if(!live_owned||sf_logged_in_user(live_user.id,&now)||now.account!=live_user.account)return -ESTALE;
    return 0;
}
int sf_live_end(void) {
    if(!live_owned)return 0;
    if(getenv("SF_TEST_LIVE_RESTORE_FAIL"))return live_error=-EIO;
    live_owned=0;live_marker("live-restored");return 0;
}
