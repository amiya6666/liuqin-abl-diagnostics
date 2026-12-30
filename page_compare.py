"""Compare two V1 photos without storing page tags. Requires Pillow."""
import argparse
from pathlib import Path
import statistics
import zlib
from PIL import Image, ImageOps

CORNERS=(90,470,1710,470,1710,2006,90,2006)

def project(points):
    # Unit square to clockwise marker centers, starting at top left.
    a,b,c,d,e,f,g,h=points
    dx,dy=a-c+e-g,b-d+f-h
    det=(c-e)*(h-f)-(g-e)*(d-f)
    if not det: raise ValueError('Degenerate markers')
    u=(dx*(h-f)-dy*(g-e))/det
    v=(dy*(c-e)-dx*(d-f))/det
    def xy(x,y):
        s,t=(x-90)/1620,(y-470)/1536
        w=1+u*s+v*t
        return ((a+(c-a+u*c)*s+(g-a+v*g)*t)/w,
                (b+(d-b+u*d)*s+(h-b+v*h)*t)/w)
    return xy

def decode(image,corners=CORNERS,threshold=128):
    im=ImageOps.exif_transpose(image).convert('L')
    xy=project(corners)
    def sample(x,y):
        i,j=xy(x,y)
        return im.getpixel((round(i),round(j)))
    if any(sample(x,y)<threshold for x,y in zip(CORNERS[::2],CORNERS[1::2])):
        raise ValueError('Check white corner centers and threshold')
    def tile(c,r):
        value=0
        for k in range(16):
            x,y=123+46*c+11*(k%4),508+46*r+11*(k//4)
            light=statistics.median(sample(x+i,y+j) for i,j in
                                    [(0,0),(-2,0),(2,0),(0,-2),(0,2)])
            value|=int(light>=threshold)<<k
        return value
    rows=[]
    for r in range(32):
        tags=[tile(c,r) for c in range(32)]
        raw=b''.join(x.to_bytes(2,'little') for x in tags)
        check=tile(32,r)|(tile(33,r)<<16)
        rows.append(tags if zlib.crc32(raw)==check else None)
    return rows

def compare(a,b):
    changed,unknown=[],[]
    for i,(x,y) in enumerate(zip(a,b,strict=True)):
        if x is None or y is None:
            unknown.extend(range(i*32,i*32+32))
        else:
            changed.extend(i*32+j for j in range(32) if x[j]!=y[j])
    return changed,unknown

def ranges(pages):
    for i,p in enumerate(pages):
        if not i or pages[i-1]+1!=p: start=p
        if i+1==len(pages) or pages[i+1]!=p+1:
            yield f'[{0xffc00000+4096*start:#x}, {0xffc00000+4096*(p+1):#x})'

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ['a','b']:
        parser.add_argument(name,type=Path)
        parser.add_argument('--corners-'+name,nargs=8,type=float,default=CORNERS,
                            help='TL TR BR BL marker centers in upright image')
    parser.add_argument('--threshold',type=int,default=128)
    args=parser.parse_args()
    a=decode(Image.open(args.a),args.corners_a,args.threshold)
    b=decode(Image.open(args.b),args.corners_b,args.threshold)
    changed,unknown=compare(a,b)
    print('Equal 16-bit tags (collisions possible):',1024-len(changed)-len(unknown))
    for label,pages in [('Changed',changed),('Unknown',unknown)]:
        print(label,len(pages),*ranges(pages))
    if unknown: raise SystemExit(2)
