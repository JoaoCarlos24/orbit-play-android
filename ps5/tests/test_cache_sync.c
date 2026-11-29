/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "cache_sync.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
struct model{unsigned char memory[41];int count,fail_at,partial,bad_guard,writes;};
static int guard(void *p){return ((struct model*)p)->bad_guard;}
static int rd(void *p,size_t off,void *out,size_t len){struct model *m=p;assert(off+len<=25);if(++m->count==m->fail_at)return -1;memcpy(out,m->memory+8+off,len);return 0;}
static int wr(void *p,size_t off,const void *in,size_t len){struct model *m=p;assert(off+len<=25);m->writes++;if(++m->count==m->fail_at){if(m->partial)memcpy(m->memory+8+off,in,len/2);return -1;}memcpy(m->memory+8+off,in,len);return 0;}
static void init(struct model *m){memset(m,0,sizeof *m);memset(m->memory,0xa5,8);memset(m->memory+33,0x5a,8);}
static void original(struct model *m){for(int i=0;i<8;i++)assert(m->memory[i]==0xa5&&m->memory[33+i]==0x5a);for(int i=8;i<33;i++)assert(!m->memory[i]);}
int main(void){
 struct model m;struct cache_sync s={0};struct cache_io io={&m,guard,rd,wr};const uint64_t id=0x123456789abc;
 init(&m);assert(!cache_apply(&s,&io,id));assert(s.applied);assert(!memcmp(m.memory+8,&id,8));assert(!memcmp(m.memory+16,"np",3));assert(cache_apply(&s,&io,id));assert(!cache_restore(&s,&io));original(&m);
 for(int partial=0;partial<2;partial++)for(int fail=1;fail<=10;fail++){
  init(&m);memset(&s,0,sizeof s);m.fail_at=fail;m.partial=partial;(void)cache_apply(&s,&io,id);(void)cache_restore(&s,&io);m.fail_at=0;assert(!cache_restore(&s,&io));original(&m);
 }
 init(&m);memset(&s,0,sizeof s);m.bad_guard=1;assert(cache_apply(&s,&io,id));assert(!m.writes);
 init(&m);memset(&s,0,sizeof s);assert(cache_apply(&s,&io,0));assert(!m.writes);
 for(int i=0;i<25;i++){init(&m);memset(&s,0,sizeof s);m.memory[8+i]=0x77;assert(cache_apply(&s,&io,id));assert(!m.writes);}
 init(&m);memset(&s,0,sizeof s);assert(!cache_apply(&s,&io,id));m.memory[8]=0xff;int w=m.writes;assert(cache_restore(&s,&io));assert(m.writes==w&&m.memory[8]==0xff);
 init(&m);memset(&s,0,sizeof s);assert(!cache_apply(&s,&io,id));m.bad_guard=1;w=m.writes;assert(cache_restore(&s,&io));assert(m.writes==w);m.bad_guard=0;assert(!cache_restore(&s,&io));original(&m);
 puts("cache-sync guards, bounded writes, 20 read/write failures, partial writes, rollback and concurrent-change checks passed");
}
