/* SPDX-License-Identifier: GPL-3.0-or-later
 * Selected-user transaction; registry layout references: OffAct / ActRemoteLink.
 * Never writes another user's slot or resets a newly assigned identity on undo.
 */
#include "preparation.h"
#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

enum { INTEGER, BINARY, STRING };
struct key { int id, type, size, offset; };
static const struct key keys[] = {
    {125830400,BINARY,8,-1}, {125859841,INTEGER,4,-1},
    {1098973184,INTEGER,4,-1}, /* Only this Remote Play enable flag is global. */
    {125830656,STRING,65,0x108}, {125874188,STRING,17,0x1ad},
    {125874183,STRING,17,0x177}, {125874190,STRING,3,0x1be},
    {125874191,STRING,6,0x1c1}, {125874192,STRING,36,0x1c7},
    {125830144,INTEGER,4,0x48}, {125831424,INTEGER,4,0x4c},
    {125831168,INTEGER,4,0x50}, {125832960,INTEGER,4,0x5c},
    {125874194,INTEGER,4,0x1f4}, {125874185,INTEGER,4,0x1f8},
    {125874186,INTEGER,4,0x1fc}, {125830912,INTEGER,4,0xa4},
    {125831936,INTEGER,4,0xb4}, {125832704,INTEGER,4,0xd0},
    {125882625,INTEGER,4,0xd4}, {125854723,INTEGER,4,0xdc},
    {125833216,INTEGER,4,0xf4}, {125874189,STRING,65,0x1100},
    {125874193,STRING,11,0x1141}, {125874195,STRING,65,0x114c}
};
#define COUNT (sizeof keys / sizeof keys[0])
#define CAP 16384
struct blob { int present, size; unsigned mode, uid, gid; unsigned char data[CAP]; };
struct snapshot { unsigned char reg[COUNT][65]; struct blob files[2]; };
struct journal {
    unsigned magic, version, state; /* 0 pending, 1 applied, 2 restoring, 3 restored */
    int user, slot;
    struct snapshot before, after;
    unsigned checksum;
};
static struct {
    char proof[65]; time_t expires; int restore;
    struct sf_user user;
    struct snapshot current;
} review;
static int native_error;
static int error_key, error_step;
int sf_preparation_available(void) {
#ifdef SF_TEST
    const char *enabled=getenv("SF_TEST_ACCOUNT_SETUP");
    return enabled && !strcmp(enabled,"1");
#else
    return 1;
#endif
}
int sf_preparation_native_error(void) { return native_error; }
int sf_preparation_error_key(void) { return error_key; }
int sf_preparation_error_step(void) { return error_step; }

/* Auto-login and the voice tutorial are user preferences, not NP preparation.
 * Auto-login is absent on the tested 13.60 console. Preserve both when present;
 * only the native invalid-ID error marks one absent. Keep the v2 journal slots
 * (byte 64 is spare for these integers). Account/NP keys remain mandatory. */
static int optional_preference(int key) {
    return key==125830144 || key==125882625;
}
static int read_registry(const struct sf_user *u, size_t i, unsigned char value[65]) {
    memset(value,0,65);
    int key=keys[i].id+(i==2?0:(u->slot-1)*65536);
    int e=sf_registry(0,key,keys[i].type,value,(size_t)keys[i].size);
    if(e && optional_preference(keys[i].id) && (uint32_t)e==0x800d0203u) {
        memset(value,0,65);value[64]=1;return 0;
    }
    if(e) {native_error=e;error_key=keys[i].id;error_step=1;return -1;}
    if(keys[i].type==STRING && !memchr(value,0,(size_t)keys[i].size)) {
        native_error=-EINVAL;error_key=keys[i].id;error_step=2;return -1;
    }
    return 0;
}

static int filesystem_error(int step) {
    native_error=errno?-errno:-EIO;error_key=0;error_step=step;return -1;
}

static unsigned checksum(const void *data, size_t size) {
    const unsigned char *p = data; unsigned crc = ~0u;
    while (size--) { crc ^= *p++; for (int i=0;i<8;i++) crc=(crc>>1)^((0u-(crc&1u))&0xedb88320u); }
    return ~crc;
}
static int full_io(int fd, void *data, size_t size, int writing) {
    unsigned char *p=data;
    while(size) { ssize_t n=writing?write(fd,p,size):read(fd,p,size);
        if(n<0 && errno==EINTR)continue;
        if(n<=0)return -1;
        p+=n;size-=(size_t)n;
    } return 0;
}
static int atomic_file(int dir, const char *name, const void *data, size_t size, unsigned mode, uid_t uid, gid_t gid) {
    char temp[96]; snprintf(temp,sizeof temp,".%s.tmp",name);
    int fd=openat(dir,temp,O_WRONLY|O_CREAT|O_TRUNC|O_NOFOLLOW,0600);
    if(fd<0)return -1;
    int e=full_io(fd,(void *)data,size,1) || fchown(fd,uid,gid) || fchmod(fd,mode & 0777) || fsync(fd);
    if(close(fd))e=-1;
    if(!e)e=renameat(dir,temp,dir,name);
    if(!e)e=fsync(dir);
    if(e)unlinkat(dir,temp,0);
    return e;
}
static int read_blob(int dir, const char *name, struct blob *b) {
    memset(b,0,sizeof *b);
    int fd=openat(dir,name,O_RDONLY|O_NOFOLLOW);
    if(fd<0)return errno==ENOENT?0:-1;
    struct stat st;
    int e=fstat(fd,&st);
    if(!e && (!S_ISREG(st.st_mode)||st.st_size<0||st.st_size>CAP))e=-1;
    if(!e) { b->present=1;b->size=(int)st.st_size;b->mode=st.st_mode&0777;b->uid=st.st_uid;b->gid=st.st_gid;
        e=full_io(fd,b->data,(size_t)b->size,0); }
    close(fd);return e;
}
static int npdir(int home, int create) {
    if(create && mkdirat(home,"np",0755) && errno!=EEXIST)return -1;
    return openat(home,"np",O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
}
static int read_snapshot(const struct sf_user *u, struct snapshot *s) {
    memset(s,0,sizeof *s);
    for(size_t i=0;i<COUNT;i++) {
        if(read_registry(u,i,s->reg[i]))return -1;
    }
    int home=sf_home_directory(u->id);if(home<0)return filesystem_error(3);
    int e=read_blob(home,"config.dat",&s->files[0]);
    if(e){filesystem_error(4);close(home);return -1;}
    int np=npdir(home,0);
    if(np<0) { if(errno!=ENOENT)e=filesystem_error(5); }
    else { if(read_blob(np,"auth.dat",&s->files[1]))e=filesystem_error(6);close(np); }
    close(home);return e;
}
static void backup_name(int user,char name[64]) { snprintf(name,64,"preparation-%08x.bin",(unsigned)user); }
static int load_journal(const struct sf_user *u, struct journal *j) {
    int dir=sf_backup_directory();if(dir<0)return -1;
    char name[64];backup_name(u->id,name);
    int fd=openat(dir,name,O_RDONLY|O_NOFOLLOW);close(dir);
    if(fd<0)return errno==ENOENT?1:-1;
    struct stat st;int e=fstat(fd,&st);
    if(!e && (!S_ISREG(st.st_mode)||st.st_size!=(off_t)sizeof *j))e=-1;
    if(!e)e=full_io(fd,j,sizeof *j,0);
    close(fd);
    if(e || j->magic!=0x53464a32 || (j->version!=2 && j->version!=3) || j->state>3 || j->user!=u->id || j->slot!=u->slot ||
       j->checksum!=checksum(j,offsetof(struct journal,checksum)))return -1;
    for(int f=0;f<2;f++) {
        struct blob *a=&j->before.files[f],*b=&j->after.files[f];
        if(a->size<0||a->size>CAP||b->size<0||b->size>CAP||a->present<0||a->present>1||b->present<0||b->present>1)return -1;
        if(j->version==2 && !b->present)return -1;
        if(j->version==3 && memcmp(a,b,sizeof *a))return -1;
    }
    /* v3 is registry-only. Reject a journal claiming ownership of other fields. */
    if(j->version==3)for(size_t i=0;i<COUNT;i++)
        if(i!=0 && i!=1 && i!=2 && i!=5 && i!=11 && memcmp(j->before.reg[i],j->after.reg[i],65))return -1;
    return 0;
}
int sf_preparation_pending(const struct sf_user *u) {
    struct journal *j=calloc(1,sizeof *j);if(!j)return -1;
    int load=load_journal(u,j);
    int pending=load<0?-1:load==1?0:j->state==0||j->state==2;
    free(j);return pending;
}
static int save_journal(struct journal *j) {
    int dir=sf_backup_directory();if(dir<0)return -1;
    char name[64];backup_name(j->user,name);
    j->checksum=checksum(j,offsetof(struct journal,checksum));
    int e=atomic_file(dir,name,j,sizeof *j,0600,(uid_t)-1,(gid_t)-1);close(dir);return e;
}
static int unchanged(const struct sf_user *u) {
    struct sf_user now;
    return !sf_user(&now) && now.id==u->id && now.slot==u->slot && now.account==u->account;
}
static int restore_snapshot(const struct snapshot *current,const struct journal *j,struct snapshot *target) {
    *target=*current;
    for(size_t i=0;i<COUNT;i++) {
        const unsigned char *before=j->before.reg[i],*after=j->after.reg[i],*now=current->reg[i];
        if(!memcmp(before,after,65))continue;
        if(j->version==3 && i==11) {
            /* Activation only adds these bits. Undo our added bits while
             * preserving unrelated flags that the console changed later. */
            unsigned a,b,c;memcpy(&a,before,4);memcpy(&b,after,4);memcpy(&c,now,4);
            unsigned mask=a^b;
            if((mask & ~0x1002u) || (a & mask) || ((c & mask) && (c & mask)!=(b & mask)))return 0;
            c=(c & ~mask)|(a & mask);memcpy(target->reg[i],&c,4);
            continue;
        }
        if(memcmp(now,before,65) && memcmp(now,after,65))return 0;
        if(i)memcpy(target->reg[i],before,65); /* Retain the assigned identity. */
    }
    if(j->version==3)return 1; /* Never own or restore profile files in v3. */
    for(int f=0;f<2;f++) {
        const struct blob *a=&j->before.files[f],*b=&j->after.files[f],*c=&current->files[f];
        struct blob *out=&target->files[f];
        if(!memcmp(a,b,sizeof *a))continue;
        if(!memcmp(c,a,sizeof *a) || !memcmp(c,b,sizeof *b)) *out=*a;
        else if(!f && a->present && b->present && c->present && a->size==b->size && b->size==c->size) {
            /* A normal login may update counters/preferences. Only revert bytes
             * we changed; refuse conflicting edits to those bytes. */
            for(int n=0;n<c->size;n++) {
                if(n>=0x100 && n<0x108)continue;
                if(a->data[n]==b->data[n])continue;
                if(c->data[n]!=a->data[n] && c->data[n]!=b->data[n])return 0;
                out->data[n]=a->data[n];
            }
        } else return 0;
        if(!f && out->present && out->size>=0x108) {
            /* Registry and config must retain the same assigned identity. */
            const unsigned char *id=current->reg[0];
            if(c->present && c->size>=0x108 &&
               memcmp(c->data+0x100,a->data+0x100,8) &&
               memcmp(c->data+0x100,b->data+0x100,8) && memcmp(c->data+0x100,id,8))return 0;
            memcpy(out->data+0x100,id,8);
        }
    }
    return 1;
}
static void build_after(const struct sf_user *u,struct journal *j) {
    /* Registry-only activation, based on OffAct's account ID/type/flags.
     * Preserve all existing flag bits and all profile/authentication files.
     * This is deliberately separate from the legacy NP template transaction. */
    j->after=j->before;
    uint64_t account=u->account;
    if(!account) { do { arc4random_buf(&account,8);account&=0x7fffffffffffffffULL; }while(!account); }
    memcpy(j->after.reg[0],&account,8);
    int enabled=1;memcpy(j->after.reg[1],&enabled,4);memcpy(j->after.reg[2],&enabled,4);
    memset(j->after.reg[5],0,65);memcpy(j->after.reg[5],"np",3);
    unsigned flags;memcpy(&flags,j->before.reg[11],4);flags|=0x1002u;
    memcpy(j->after.reg[11],&flags,4);
}
static int write_snapshot(const struct sf_user *u,const struct snapshot *s,const struct snapshot *expected,int files) {
    int e=0;
    if(files) {
        int home=sf_home_directory(u->id);if(home<0)return -1;
        int np=npdir(home,s->files[1].present);
        for(int i=0;i<2;i++) {
            if(!memcmp(&s->files[i],&expected->files[i],sizeof(struct blob)))continue;
            int dir=i?np:home;const char *name=i?"auth.dat":"config.dat";
            if(dir<0) { if(s->files[i].present || errno!=ENOENT)e=-1;continue; }
            if(!unchanged(u)){e=-1;break;}
            struct blob current;
            if(read_blob(dir,name,&current)||memcmp(&current,&expected->files[i],sizeof current)){e=-1;break;}
            const struct blob *b=&s->files[i];
            if(b->present)e=atomic_file(dir,name,b->data,(size_t)b->size,b->mode,b->uid,b->gid);
            else { e=unlinkat(dir,name,0);if(e && errno==ENOENT)e=0;if(!e)e=fsync(dir); }
            if(e){filesystem_error(9+i);break;}
            if(read_blob(dir,name,&current)){filesystem_error(9+i);e=-1;break;}
            if(memcmp(&current,b,sizeof current)) {
                native_error=-EIO;error_key=0;error_step=9+i;e=-1;break;
            }
        }
        if(np>=0)close(np);
        close(home);
        if(e)return -1;
    }
    /* Identity is written last, after every other mutation has succeeded. */
    for(size_t n=1;n<=COUNT;n++) {
        size_t i=n%COUNT;
        if(!memcmp(s->reg[i],expected->reg[i],65))continue;
        if(!unchanged(u))return -1;
        int key=keys[i].id+(i==2?0:(u->slot-1)*65536);
        unsigned char current[65]={0};
        if(read_registry(u,i,current))return -1;
        if(memcmp(current,expected->reg[i],65))return -1;
        if(optional_preference(keys[i].id) && (current[64] || s->reg[i][64]))return -1;
        e=sf_registry(1,key,keys[i].type,(void *)s->reg[i],(size_t)keys[i].size);
        if(e){native_error=e;error_key=keys[i].id;error_step=7;return -1;}
        /* A successful setter is not proof that the value was accepted.
         * Verify each field before reaching the identity write at the end. */
        if(read_registry(u,i,current))return -1;
        if(memcmp(current,s->reg[i],65)) {
            native_error=-EIO;error_key=keys[i].id;error_step=8;return -1;
        }
    }
    struct snapshot *check=calloc(1,sizeof *check);if(!check)return -1;
    e=read_snapshot(u,check);
    if(!e) {
        for(size_t i=0;i<COUNT;i++)if(memcmp(s->reg[i],expected->reg[i],65) && memcmp(check->reg[i],s->reg[i],65)) {
            native_error=-EIO;error_key=keys[i].id;error_step=8;e=-1;break;
        }
        for(int i=0;files&&!e&&i<2;i++)if(memcmp(&s->files[i],&expected->files[i],sizeof(struct blob)) && memcmp(&check->files[i],&s->files[i],sizeof(struct blob))) {
            native_error=-EIO;error_key=0;error_step=9+i;e=-1;
        }
    }
    free(check);return e;
}
const char *sf_prepare_review(const struct sf_user *u,int restore,char proof[65],int *new_identity,int *recovering) {
    review.proof[0]=0;native_error=error_key=error_step=0;
    if(!restore && !sf_preparation_available())return "setup_unavailable";
    if(u->id<=0||u->slot<1||u->slot>16)return "inactive";
    /* Every valid slot can opt in; writes still require its unchanged, one-use review. */
    struct journal *j=calloc(1,sizeof *j);if(!j)return "backup_failed";
    int load=load_journal(u,j);
    const char *error=NULL;
    if(load<0)error="backup_invalid";
    else if(restore && load==1)error="no_backup";
    else if(!restore && !load && j->state!=3)error=j->state==1?"already_prepared":"recovery_required";
    else if(read_snapshot(u,&review.current))error="snapshot_failed";
    else if(restore) {
        struct snapshot *target=calloc(1,sizeof *target);
        if(!target)error="backup_failed";
        else if(!restore_snapshot(&review.current,j,target))error="restore_conflict";
        free(target);
    }
    if(!error && !unchanged(u))error="user_changed";
    if(!error) {
        unsigned char random[32];arc4random_buf(random,sizeof random);
        for(int i=0;i<32;i++)snprintf(review.proof+2*i,3,"%02x",random[i]);
        review.user=*u;review.restore=restore;review.expires=time(NULL)+120;
        strcpy(proof,review.proof);*new_identity=!restore&&!u->account;*recovering=restore&&j->state!=1;
    }
    if(error && !native_error && !strcmp(error,"snapshot_failed"))native_error=errno?-errno:-1;
    free(j);return error;
}
const char *sf_prepare_commit(const struct sf_user *u,int restore,const char *proof) {
    native_error=error_key=error_step=0;
    if(!restore && !sf_preparation_available()){review.proof[0]=0;return "setup_unavailable";}
    if(!review.proof[0]||strcmp(proof,review.proof)||review.restore!=restore||time(NULL)>review.expires)return "review_required";
    review.proof[0]=0;
    if(u->id!=review.user.id||u->slot!=review.user.slot||u->account!=review.user.account||!unchanged(u))return "user_changed";
    struct journal *j=calloc(1,sizeof *j);struct snapshot *now=calloc(1,sizeof *now);
    if(!j||!now){free(j);free(now);return "backup_failed";}
    const char *error=NULL;
    if(read_snapshot(u,now)||memcmp(now,&review.current,sizeof *now))error="review_required";
    else if(restore) {
        if(load_journal(u,j)||!restore_snapshot(&review.current,j,now))error="restore_conflict";
        else {
            j->state=2;
            if(save_journal(j))error="backup_failed";
            else {
                if(write_snapshot(u,now,&review.current,j->version==2))error="recovery_required";
                else {j->state=3;if(save_journal(j))error="recovery_required";}
            }
        }
    } else {
        int load=load_journal(u,j);
        if(load<0||(!load&&j->state!=3))error="backup_invalid";
        else {
            memset(j,0,sizeof *j);j->magic=0x53464a32;j->version=3;j->user=u->id;j->slot=u->slot;
            j->before=*now;build_after(u,j);
            if(save_journal(j))error="backup_failed";
            else if(write_snapshot(u,&j->after,&j->before,0)) {
                /* Leave the durable before/after journal for reviewed recovery after any failure. */
                error="recovery_required";
            } else {j->state=1;if(save_journal(j))error="recovery_required";}
        }
    }
    if(error && !native_error && (!strcmp(error,"backup_failed")||!strcmp(error,"recovery_required")))native_error=errno?-errno:-1;
    free(now);free(j);return error;
}
