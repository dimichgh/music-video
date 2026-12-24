"""Flash check (WCAG-like): opposing luminance swings of 10 % over at least 25 % of the picture, more than 3 pairs in a second."""
import subprocess,sys,numpy as np
for p in sys.argv[1:]:
    raw=subprocess.run(['ffmpeg','-v','error','-i',p,'-vf','scale=64:64:flags=area,fps=24','-f','rawvideo','-pix_fmt','gray','-'],capture_output=True).stdout
    a=(np.frombuffer(raw,np.uint8).reshape(-1,64*64)/255.)**2.2; ref=a[0].copy(); d=np.zeros(4096); ev=np.zeros((len(a),4096),bool)
    for i in range(1,len(a)):
        up=(a[i]-ref>.10)&(np.minimum(a[i],ref)<.8); dn=(ref-a[i]>.10)&(np.minimum(a[i],ref)<.8)
        new=(up&(d<=0))|(dn&(d>=0)); ev[i]=new; d[up]=1; d[dn]=-1; m=up|dn; ref[m]=a[i][m]
        ref=np.where((d>0)&~m,np.maximum(ref,a[i]),np.where((d<0)&~m,np.minimum(ref,a[i]),ref))
    c=np.cumsum(ev,0); w=c.copy(); w[24:]-=c[:-24]; bad=(w>6).mean(1); print(p.split('/')[-1],'worst share of picture flashing >3/s:',round(float(bad.max()),3),'at',round(int(bad.argmax())/24,1),'s','OK' if bad.max()<.25 else 'FLASH')
