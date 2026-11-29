/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "permission_sync.h"
#include <assert.h>
#include <errno.h>
#include <stdio.h>
#include <string.h>
/* A console's permission and its get and set functions, with ways to fail. */
struct model{int value,calls,fail_at,bad_guard,sets,silent_get,wide_get,deaf_set,odd;};
static int guard(void *p){return ((struct model*)p)->bad_guard?-ESTALE:0;}
static int get(void *p,int *out){
 struct model *m=p;
 if(++m->calls==m->fail_at)return -5;
 if(m->silent_get)return 0;                      /* success, nothing written */
 if(m->wide_get){*(unsigned char*)out=(unsigned char)m->value;return 0;} /* one byte, as a bool getter */
 *out=m->odd?7:m->value;return 0;
}
static int set(void *p,int value){
 struct model *m=p;m->sets++;
 if(++m->calls==m->fail_at)return -5;
 if(!m->deaf_set)m->value=value;
 return 0;
}
int main(void){
 struct model m;struct permission_sync s;const struct permission_io io={&m,guard,get,set};
#define START(v) memset(&m,0,sizeof m);memset(&s,0,sizeof s);m.value=(v)
 /* Off: turned on, then put back off. */
 START(0);assert(!permission_apply(&s,&io));assert(m.value==1&&s.armed&&s.dirty&&m.sets==1);
 assert(permission_apply(&s,&io)==-EBUSY);
 assert(!permission_restore(&s,&io));assert(m.value==0&&!s.armed&&!s.dirty&&m.sets==2);
 assert(!permission_restore(&s,&io));assert(m.sets==2);
 /* Already on: never written, and left on afterwards. */
 START(1);assert(!permission_apply(&s,&io));assert(s.armed&&!s.dirty);assert(!permission_restore(&s,&io));assert(m.value==1&&!m.sets);
 /* A getter that writes one byte, as a bool getter does, is read the same. */
 START(0);m.wide_get=1;assert(!permission_apply(&s,&io));assert(m.value==1);assert(!permission_restore(&s,&io));assert(m.value==0);
 /* Getters that cannot be believed: nothing is ever set. */
 START(0);m.silent_get=1;assert(permission_apply(&s,&io)==-EINVAL);assert(!m.sets&&!s.armed);
 START(0);m.odd=1;assert(permission_apply(&s,&io)==-EINVAL);assert(!m.sets&&!s.armed);
 START(0);m.bad_guard=1;assert(permission_apply(&s,&io)==-ESTALE);assert(!m.sets&&!m.calls&&!s.armed);
 /* Each of the five calls of turning it on failing in turn: an error, and the permission is
  * off again without anything left owned. */
 for(int fail=1;fail<=5;fail++){
  START(0);m.fail_at=fail;assert(permission_apply(&s,&io)==-5);assert(m.value==0&&!s.armed&&!s.dirty);
 }
 /* Each of the five calls of putting it back failing in turn: it stays owned, and the next
  * restore finishes the job. */
 for(int fail=1;fail<=5;fail++){
  START(0);assert(!permission_apply(&s,&io));m.calls=0;m.fail_at=fail;
  assert(permission_restore(&s,&io)==-5);assert(s.armed);
  m.fail_at=0;assert(!permission_restore(&s,&io));assert(m.value==0&&!s.armed);
 }
 /* Already on, and a read failing: nothing owned, nothing written. */
 for(int fail=1;fail<=2;fail++){START(1);m.fail_at=fail;assert(permission_apply(&s,&io)==-5);assert(m.value==1&&!s.armed&&!m.sets);}
 /* A set the console ignores is reported, with nothing left owned. */
 START(0);m.deaf_set=1;assert(permission_apply(&s,&io)==-EIO);assert(m.value==0&&!s.armed);
 /* The profile changing after the set: put back at once. */
 START(0);assert(!permission_apply(&s,&io));m.bad_guard=1;int sets=m.sets;assert(permission_restore(&s,&io)==-ESTALE);assert(m.sets==sets&&s.armed&&m.value==1);
 m.bad_guard=0;assert(!permission_restore(&s,&io));assert(m.value==0);
 /* Turned off by someone else meanwhile: already as before, so not written again. */
 START(0);assert(!permission_apply(&s,&io));m.value=0;sets=m.sets;assert(!permission_restore(&s,&io));assert(m.sets==sets&&!s.armed);
 puts("permission-sync getter proof, guards, 12 call failures, ignored sets and restore checks passed");
}
