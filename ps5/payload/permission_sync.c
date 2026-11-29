/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "permission_sync.h"
#include <errno.h>
/* A getter is believed only when it writes its answer: asked twice, over two
 * different starting values, it must give the same 0 or 1 both times. One that
 * returns success without writing would otherwise hide what a set changed. */
static int read_checked(const struct permission_io *io,int *out){
 int a=0,b=1,rc=io->get(io->ctx,&a);
 if(!rc)rc=io->get(io->ctx,&b);
 if(rc)return rc;
 if(a!=b||(a!=0&&a!=1))return -EINVAL;
 *out=a;return 0;
}
int permission_restore(struct permission_sync *s,const struct permission_io *io){
 if(!s->armed)return 0;
 if(s->dirty){
  int now=-1,rc=io->guard(io->ctx);
  if(!rc)rc=read_checked(io,&now);
  /* Only a value this module may have left is put back. */
  if(!rc&&now!=s->before)rc=io->set(io->ctx,s->before);
  if(!rc)rc=read_checked(io,&now);
  if(!rc&&now!=s->before)rc=-EIO;
  if(rc)return rc;
 }
 s->armed=0;s->dirty=0;return 0;
}
int permission_apply(struct permission_sync *s,const struct permission_io *io){
 if(s->armed)return -EBUSY;
 int now=-1,rc=io->guard(io->ctx);
 if(!rc)rc=read_checked(io,&s->before);
 if(rc)return rc;
 s->armed=1;s->dirty=0;
 /* Already allowed: nothing to change, and nothing to put back. */
 if(s->before)return 0;
 rc=io->guard(io->ctx);
 if(!rc){s->dirty=1;rc=io->set(io->ctx,1);}
 if(!rc)rc=read_checked(io,&now);
 if(!rc&&now!=1)rc=-EIO;
 if(!rc)rc=io->guard(io->ctx);
 if(rc)(void)permission_restore(s,io);
 return rc;
}
