/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "cache_sync.h"
#include <string.h>
static int write_verified(const struct cache_io *io,size_t off,const void *p,size_t n){
 unsigned char got[25];
 if(n>sizeof got||io->guard(io->ctx)||io->write(io->ctx,off,p,n))return -1;
 return io->read(io->ctx,off,got,n)||memcmp(got,p,n)?-1:0;
}
int cache_restore(struct cache_sync *s,const struct cache_io *io){
 if(!s->armed)return 0;
 unsigned char now[25];
 if(io->guard(io->ctx)||io->read(io->ctx,0,now,sizeof now))return s->rollback_error=-1;
 /* A partially failed write may contain any byte from before or after. Refuse
  * unrelated values, rather than overwriting a concurrent account update. */
 if(s->applied&&!s->restoring){
  if((memcmp(now,s->before,8)&&memcmp(now,s->after,8))||(memcmp(now+8,s->before+8,17)&&memcmp(now+8,s->after+8,17)))return s->rollback_error=-1;
 }else{
  for(size_t i=0;i<sizeof now;i++)if(now[i]!=s->before[i]&&now[i]!=s->after[i])return s->rollback_error=-1;
 }
 s->restoring=1;
 /* Withdraw the ID before restoring its environment. */
 if(write_verified(io,0,s->before,8)||write_verified(io,8,s->before+8,17))return s->rollback_error=-1;
 s->armed=0;s->applied=0;s->restoring=0;s->rollback_error=0;return 0;
}
int cache_apply(struct cache_sync *s,const struct cache_io *io,uint64_t account){
 if(s->armed||!account||io->guard(io->ctx)||io->read(io->ctx,0,s->before,sizeof s->before))return -1;
 for(size_t i=0;i<sizeof s->before;i++)if(s->before[i])return -1;
 memset(s->after,0,sizeof s->after);memcpy(s->after,&account,8);memcpy(s->after+8,"np",3);
 s->armed=1;s->applied=0;s->restoring=0;s->rollback_error=0;
 /* Populate the environment first, publish the existing ID last. */
 if(write_verified(io,8,s->after+8,17)||write_verified(io,0,s->after,8)){
  (void)cache_restore(s,io);return -1;
 }
 s->applied=1;return 0;
}
