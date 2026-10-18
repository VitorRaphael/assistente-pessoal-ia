import time
def ctx():
    for l in open('/proc/stat'):
        if l.startswith('ctxt'): return int(l.split()[1])
def sirq():
    d={}
    for l in open('/proc/softirqs').read().splitlines()[1:]:
        f=l.split(); d[f[0].rstrip(':')]=sum(map(int,f[1:]))
    return d
def idle():
    f=open('/proc/stat').readline().split()[1:]; v=list(map(int,f)); return v[3], sum(v)
a,s1,i1=ctx(),sirq(),idle(); time.sleep(4); b,s2,i2=ctx(),sirq(),idle()
print(f"trocas de contexto: {(b-a)/4:,.0f}/s | tasklet: {(s2['TASKLET']-s1['TASKLET'])/4:,.0f}/s | HI: {(s2['HI']-s1['HI'])/4:,.0f}/s | CPU ociosa: {100*(i2[0]-i1[0])/(i2[1]-i1[1]):.1f}%")
