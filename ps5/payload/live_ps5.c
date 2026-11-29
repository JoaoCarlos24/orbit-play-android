/* SPDX-License-Identifier: GPL-3.0-or-later
 * Firmware 13.60: selected-user volatile Remote Play readiness.
 * No registry, account file, save, authentication template or code writes.
 * Locate the executable mapping by a checked firmware signature, then validate
 * the unique NP object and its identity before every bounded cache write.
 *
 * Other firmware: only the selected user's Remote Play permission, through the
 * console's own exported get and set functions, for the length of the stream.
 * None of the 13.60 offsets, process reads or cache writes are used there.
 */
#include "live.h"
#include "cache_sync.h"
#include "permission_sync.h"
#include <errno.h>
#include <stddef.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/sysctl.h>
#include <sys/user.h>
#include <unistd.h>
#include <ps5/kernel.h>

int sceRegMgrGetInt(int,int *);
int sceRegMgrGetBin(int,void *,size_t);
int sceRegMgrGetStr(int,char *,size_t);

static struct sf_user selected;
static int core,active,permission_before,permission_dirty,last_error,step;
static uintptr_t layout,object,permission_get,permission_set;
static struct cache_sync cache;
/* Set for firmware other than 13.60: the permission alone, by the exported functions. */
static int partial;
static uintptr_t permission_exported;
static struct permission_sync allowed;
static const unsigned char signature[]={0x81,0xc4,0x18,0x04,0x00,0x00,0x5b,0x41,0x5e,0x41,0x5f,0x5d,0xc3,0xe8,0x6a,0x2c};
#define FW_1360 325058567u
#define SIGNATURE_OFFSET 0x91e84u
#define MANAGER_OFFSET 0x1550d50u
#define VTABLE_OFFSET 0x1448830u

static int address_valid(uintptr_t address,size_t length) {
    return address>=65536 && address<0x800000000000ULL && length<=0x800000000000ULL-address;
}
static int copied(int pid,uintptr_t address,void *buffer,size_t length) {
    if(!address_valid(address,length))return -EFAULT;
    unsigned char *p=buffer;
    while(length) {
        size_t n=4096-(address&4095);if(n>length)n=length;
        if(kernel_proc_copyout(pid,address,p,n))return -EFAULT;
        address+=n;p+=n;length-=n;
    }
    return 0;
}
static int find_core(void) {
    int mib[4]={CTL_KERN,KERN_PROC,KERN_PROC_PROC,0},pid=0;size_t n=0;
    if(sysctl(mib,4,NULL,&n,NULL,0)||!n||n>16*1024*1024)return 0;
    char *data=malloc(n);if(!data)return 0;
    if(sysctl(mib,4,data,&n,NULL,0)){free(data);return 0;}
    for(size_t off=0;off+sizeof(struct kinfo_proc)<=n;) {
        struct kinfo_proc *p=(void*)(data+off);
        if(p->ki_structsize<(int)sizeof *p||(size_t)p->ki_structsize>n-off){pid=0;break;}
        if(!strcmp(p->ki_comm,"SceShellCore")) {
            if(pid||p->ki_stat==4||(p->ki_flag&P_TRACED)){pid=0;break;}
            pid=p->ki_pid;
        }
        off+=(size_t)p->ki_structsize;
    }
    free(data);return pid;
}
static int locate_layout(void) {
    int mib[4]={CTL_KERN,KERN_PROC,KERN_PROC_VMMAP,core};size_t n=0;
    if(sysctl(mib,4,NULL,&n,NULL,0)||!n||n>4*1024*1024)return -ENOTSUP;
    char *maps=malloc(n);if(!maps)return -ENOMEM;
    if(sysctl(mib,4,maps,&n,NULL,0)){free(maps);return -EIO;}
    uintptr_t candidate=0;int matches=0;
    for(size_t off=0;off+offsetof(struct kinfo_vmentry,kve_path)<=n;) {
        struct kinfo_vmentry *v=(void*)(maps+off);
        if(v->kve_structsize<(int)offsetof(struct kinfo_vmentry,kve_path)||(size_t)v->kve_structsize>n-off){free(maps);return -EIO;}
        off+=(size_t)v->kve_structsize;
        if(!(v->kve_protection&KVME_PROT_EXEC)||(v->kve_protection&KVME_PROT_WRITE)||v->kve_end<=v->kve_start||v->kve_end-v->kve_start<SIGNATURE_OFFSET+sizeof signature)continue;
        unsigned char bytes[sizeof signature];
        if(!copied(core,v->kve_start+SIGNATURE_OFFSET,bytes,sizeof bytes)&&!memcmp(bytes,signature,sizeof bytes)){matches++;candidate=v->kve_start;}
    }
    free(maps);if(matches!=1)return -ENOTSUP;
    layout=candidate;return 0;
}
static int registry_matches(void) {
    if(selected.id<=0||selected.slot<1||selected.slot>16||!selected.account)return -ESTALE;
    int matches=0;
    for(int i=0;i<16;i++) {
        int uid=0;
        if(!sceRegMgrGetInt(125829376+i*65536,&uid)&&uid==selected.id) {
            uint64_t account=0;char environment[17]={0};
            if(i+1!=selected.slot||sceRegMgrGetBin(125830400+i*65536,&account,8)||account!=selected.account||sceRegMgrGetStr(125874183+i*65536,environment,sizeof environment)||memcmp(environment,"np\0",3))return -ESTALE;
            matches++;
        }
    }
    return matches==1?0:-ESTALE;
}
static int user_matches(int found,const struct sf_user *now) {
    return found||now->id!=selected.id||now->slot!=selected.slot||now->account!=selected.account||!now->enabled?-ESTALE:0;
}
static int foreground_matches(void) {
    struct sf_user now;int found=sf_user(&now);
    return user_matches(found,&now);
}
static int logged_in_matches(void) {
    struct sf_user now;int found=sf_logged_in_user(selected.id,&now);
    return user_matches(found,&now);
}
static int locate_object(uintptr_t *found) {
    uintptr_t head=0,node=0;int matches=0,walked=0;
    if(copied(core,layout+MANAGER_OFFSET+0x68,&head,8)||!head||copied(core,head+8,&node,8))return -EFAULT;
    while(node!=head&&walked++<32) {
        uintptr_t next=0,candidate=0;int uid=0;
        if(copied(core,node+8,&next,8)||copied(core,node+16,&candidate,8)||copied(core,candidate+12,&uid,4))return -EFAULT;
        if(uid==selected.id){*found=candidate;matches++;}
        node=next;
    }
    if(node!=head||matches!=1)return -ESTALE;
    uintptr_t vtable=0;int inner_user=0;
    return copied(core,*found,&vtable,8)||vtable!=layout+VTABLE_OFFSET||copied(core,*found+0x78,&inner_user,4)||inner_user!=selected.id?-ESTALE:0;
}
/* Rollback may run after a foreground switch, but never against a reused slot
 * or a replacement NP object. No stale object pointer is dereferenced first. */
static int cache_guard(void *unused) {
    (void)unused;uintptr_t current=0;unsigned char bytes[sizeof signature];
    if(kernel_get_fw_version()!=FW_1360||find_core()!=core||registry_matches()||copied(core,layout+SIGNATURE_OFFSET,bytes,sizeof bytes)||memcmp(bytes,signature,sizeof bytes)||locate_object(&current)||current!=object)return -ESTALE;
    return 0;
}
/* Writes need the selected user in the foreground. Once the stream holds the
 * permission, it stays while that user is logged in, as the PS5's own Remote
 * Play does while someone else plays in the foreground. */
static int apply_guard(void *unused) {return foreground_matches()||cache_guard(unused)?-ESTALE:0;}
static int keep_guard(void *unused) {return logged_in_matches()||cache_guard(unused)?-ESTALE:0;}
static int cache_read(void *unused,size_t off,void *data,size_t n) {
    (void)unused;if(off>25||n>25-off)return -EINVAL;
    return copied(core,object+0x80+off,data,n);
}
static int cache_write(void *unused,size_t off,const void *data,size_t n) {
    (void)unused;if(off>25||n>25-off)return -EINVAL;
    uintptr_t address=object+0x80+off;const unsigned char *p=data;
    while(n){size_t part=4096-(address&4095);if(part>n)part=n;if(kernel_proc_copyin(core,p,address,part))return -EFAULT;address+=part;p+=part;n-=part;}
    return 0;
}
static const struct cache_io apply_io={NULL,apply_guard,cache_read,cache_write};
static const struct cache_io restore_io={NULL,cache_guard,cache_read,cache_write};
static int permission_symbols(void) {
    uint32_t handle=0;
    if(kernel_dynlib_handle(-1,"libSceUserService.sprx",&handle)||!handle)return -ENOTSUP;
    uintptr_t getter=kernel_dynlib_dlsym(-1,handle,"sceUserServiceGetIsRemotePlayAllowed");
    permission_set=kernel_dynlib_dlsym(-1,handle,"sceUserServiceSetIsRemotePlayAllowed");
    unsigned char code[96];
    if(!getter||!permission_set||copied(getpid(),getter,code,sizeof code))return -ENOTSUP;
    int found=0;
    for(size_t i=0;i+7<=sizeof code;i++)if(code[i]==0x48&&code[i+1]==0x8d&&code[i+2]==0x05) {
        int32_t delta;memcpy(&delta,code+i+3,4);
        if(copied(getpid(),getter+i+7+delta,&permission_get,8))return -EFAULT;
        found=1;break;
    }
    /* The exported getter is a thunk. Backend property 7 returns the integer
     * RemotePlayAllowed value through argument three on this firmware. */
    static const unsigned char prefix[]={0x48,0x89,0xd1,0x89,0xf2,0x89,0xfe};
    return !found||copied(getpid(),permission_get,code,sizeof prefix)||memcmp(code,prefix,sizeof prefix)?-ENOTSUP:0;
}
static int permission_read(int *out) {
    int rc=((int(*)(int,int,int*))permission_get)(selected.id,7,out);
    return rc?rc:(*out==0||*out==1?0:-EINVAL);
}
/* Off 13.60 the exported functions are used as they are named: what they mean
 * does not depend on a firmware's layout. Both must exist. */
static int permission_exports(void) {
    uint32_t handle=0;
    if(kernel_dynlib_handle(-1,"libSceUserService.sprx",&handle)||!handle)return -ENOENT;
    permission_exported=kernel_dynlib_dlsym(-1,handle,"sceUserServiceGetIsRemotePlayAllowed");
    permission_set=kernel_dynlib_dlsym(-1,handle,"sceUserServiceSetIsRemotePlayAllowed");
    return permission_exported&&permission_set?0:-ENOENT;
}
static int allowed_get(void *unused,int *out) {(void)unused;return ((int(*)(int,int*))permission_exported)(selected.id,out);}
static int allowed_set(void *unused,int value) {(void)unused;return ((int(*)(int,int))permission_set)(selected.id,value);}
/* As on 13.60: turning it on needs the selected user in the foreground; putting
 * it back only needs that slot to still hold the same account. */
static int allow_guard(void *unused) {(void)unused;return foreground_matches()||registry_matches()?-ESTALE:0;}
static int disallow_guard(void *unused) {(void)unused;return registry_matches()?-ESTALE:0;}
static const struct permission_io allow_io={NULL,allow_guard,allowed_get,allowed_set};
static const struct permission_io disallow_io={NULL,disallow_guard,allowed_get,allowed_set};
int sf_live_pending(void) {return active||permission_dirty||cache.armed||allowed.armed;}
int sf_live_error(void) {return last_error;}
int sf_live_step(void) {return step;}
int sf_live_mode(void) {return !active?0:partial?2:1;}
int sf_live_end(void) {
    int error=0;active=0;
    if(permission_dirty) {
        int now=-1;
        if(registry_matches()||permission_read(&now))error=-ESTALE;
        else {
            if(now!=permission_before)error=((int(*)(int,int))permission_set)(selected.id,permission_before);
            if(!error&&(permission_read(&now)||now!=permission_before))error=-EIO;
            if(!error)permission_dirty=0;
        }
    }
    if(cache_restore(&cache,&restore_io))error=-EIO;
    if(permission_restore(&allowed,&disallow_io))error=-EIO;
    if(error){last_error=error;step=9;}
    return error;
}
int sf_live_begin(const struct sf_user *user) {
    if(sf_live_pending())return -EBUSY;
    selected=*user;object=layout=0;core=0;permission_get=permission_set=permission_exported=0;
    memset(&cache,0,sizeof cache);memset(&allowed,0,sizeof allowed);last_error=0;step=1;
    partial=kernel_get_fw_version()!=FW_1360;
#ifdef SF_LIVE_PERMISSION_ONLY
    /* A test build: 13.60 takes the other firmware's path, to check it on known hardware. */
    partial=1;
#endif
    int rc=foreground_matches();if(rc)goto fail;
    rc=registry_matches();if(rc)goto fail;
    if(partial) {
        step=3;rc=permission_exports();if(rc)goto fail;
        step=5;rc=permission_apply(&allowed,&allow_io);if(rc)goto fail;
        active=1;step=6;return 0;
    }
    step=2;core=find_core();if(core<=1){rc=-ESRCH;goto fail;}
    rc=locate_layout();if(rc)goto fail;
    rc=locate_object(&object);if(rc)goto fail;
    step=3;rc=permission_symbols();if(rc)goto fail;
    rc=permission_read(&permission_before);if(rc)goto fail;
    step=4;
    unsigned char now[25],expected[25]={0},zero[25]={0},logged=0;
    memcpy(expected,&selected.account,8);memcpy(expected+8,"np",3);
    rc=apply_guard(NULL);if(rc)goto fail;
    if(copied(core,object+0x14,&logged,1)||logged!=1||cache_read(NULL,0,now,25)){rc=-ESTALE;goto fail;}
    if(memcmp(now,expected,25)) {
        int state=-1;
        if(memcmp(now,zero,25)){rc=-ENOTSUP;goto fail;}
        /* NP reports the old state briefly after our previous cache rollback.
         * Wait only while the exact cache remains empty and state is the known
         * transitional value 1. Never relax the zero-cache/identity guards. */
        for(int attempt=0;attempt<=30;attempt++) {
            rc=apply_guard(NULL);if(rc)goto fail;
            if(cache_read(NULL,0,now,25)||memcmp(now,zero,25)||copied(core,object+0x10,&state,4)){rc=-ESTALE;goto fail;}
            if(state==0)break;
            if(state!=1){rc=-ENOTSUP;goto fail;}
            if(attempt==30){rc=-EAGAIN;goto fail;}
            usleep(50000);
        }
        rc=cache_apply(&cache,&apply_io,selected.account);if(rc)goto fail;
    }
    step=5;rc=apply_guard(NULL);if(rc)goto fail;
    int current=-1;rc=permission_read(&current);if(rc)goto fail;
    if(current!=permission_before){rc=-ESTALE;goto fail;}
    if(!permission_before) {
        permission_dirty=1;
        rc=((int(*)(int,int))permission_set)(selected.id,1);if(rc)goto fail;
        rc=permission_read(&current);if(rc||current!=1){if(!rc)rc=-EIO;goto fail;}
    }
    rc=apply_guard(NULL);if(rc)goto fail;
    active=1;step=6;return 0;
fail:
    last_error=rc;int failed_step=step;
    if(!sf_live_end())step=failed_step;
    /* Off 13.60 this is an extra the stream did without before: when it cannot
     * be done and nothing is left changed, the stream goes on without it. The
     * step and code stay for the log. */
    if(partial&&!sf_live_pending())return -ENOTSUP;
    return rc;
}
int sf_live_check(void) {
    if(!active)return -ENOENT;
    if(partial) {
        int kept=logged_in_matches()||registry_matches()?-ESTALE:0;
        if(kept){last_error=kept;step=7;}
        return kept;
    }
    unsigned char now[25],expected[25]={0};
    memcpy(expected,&selected.account,8);memcpy(expected+8,"np",3);
    int rc=keep_guard(NULL);
    if(!rc&&(cache_read(NULL,0,now,25)||memcmp(now,expected,25)))rc=-ESTALE;
    if(rc){last_error=rc;step=7;}
    return rc;
}
