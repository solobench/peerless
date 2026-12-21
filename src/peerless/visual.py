"""Local analysis only. Decode reviewed raster bytes via macOS ImageIO. Store tile hashes only."""
import ctypes as ct
import json, os, stat
from pathlib import Path
from .evidence import Refused, digest, pack
from .lifecycle import observe

def load(root,path):
    parts=Path(path).parts
    if not parts or Path(path).suffix.lower() not in ('.png','.jpeg','.jpg') or '..' in parts or Path(path).is_absolute():raise Refused('select a reviewed PNG or JPEG')
    fd=os.open(root,os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        for part in parts[:-1]:
            nxt=os.open(part,os.O_DIRECTORY|os.O_NOFOLLOW,dir_fd=fd)
            os.close(fd);fd=nxt
        with os.fdopen(os.open(parts[-1],os.O_NOFOLLOW|os.O_NONBLOCK,dir_fd=fd),'rb') as f:
            st=os.fstat(f.fileno())
            if st.st_nlink!=1 or not stat.S_ISREG(st.st_mode) or st.st_size>8_000_000:raise Refused('image size or type')
            data=f.read(8_000_001)
            if len(data)!=st.st_size or os.fstat(f.fileno()).st_mtime_ns!=st.st_mtime_ns:raise Refused('image changed')
            if not data.startswith((b'\x89PNG\r\n\x1a\n',b'\xff\xd8\xff')):raise Refused('unsupported image')
            return data
    finally:os.close(fd)

def tiles(data):
    ptr=ct.c_void_p;size=ct.c_size_t
    def lib(name):return ct.CDLL('/System/Library/Frameworks/'+name+'.framework/'+name)
    cg=lib('CoreGraphics');io=lib('ImageIO');cf=lib('CoreFoundation')
    def fn(lib,name,out,*args):
        f=getattr(lib,name);f.argtypes=args;f.restype=out;return f
    release=fn(cf,'CFRelease',None,ptr)
    objects=[]
    def keep(obj):
        if not obj:raise Refused('cannot decode image')
        objects.append(obj);return obj
    class Rect(ct.Structure):
        _fields_=[(k,ct.c_double) for k in 'xywh']
    try:
        buf=keep(fn(cf,'CFDataCreate',ptr,ptr,ct.c_char_p,size)(None,data,len(data)))
        src=keep(fn(io,'CGImageSourceCreateWithData',ptr,ptr,ptr)(buf,None))
        img=keep(fn(io,'CGImageSourceCreateImageAtIndex',ptr,ptr,size,ptr)(src,0,None))
        w,h=[fn(cg,'CGImageGet'+k,size,ptr)(img) for k in ('Width','Height')]
        if not 0<w*h<=16000000 or max(w,h)>12000:raise Refused('pixel limit')
        rgb=keep(fn(cg,'CGColorSpaceCreateDeviceRGB',ptr)())
        raw=ct.create_string_buffer(w*h*4)
        context=keep(fn(cg,'CGBitmapContextCreate',ptr,ptr,size,size,size,size,ptr,ct.c_uint)(raw,w,h,8,w*4,rgb,1))
        fn(cg,'CGContextDrawImage',None,ptr,Rect,ptr)(context,Rect(0,0,w,h),img)
        result={}
        for y in range(0,h,64):
            for x in range(0,w,64):
                result[f'{x},{y}']=digest(b''.join(raw[(r*w+x)*4:(r*w+min(w,x+64))*4] for r in range(y,min(h,y+64))))
        return dict(width=w,height=h,regions=result)
    finally:
        for obj in reversed(objects):release(obj)

def compare(db,root,b,path):
    raw=load(root,path);sha=digest(raw)
    before=db.execute('SELECT sha,tiles FROM file_snapshots WHERE project=? AND path=?',(b['project'],path)).fetchone()
    old=json.loads(before[1]) if before and before[1] else {}
    same=bool(before and before[0]==sha)
    now=old if same else tiles(raw)
    changed=[list(map(int,k.split(','))) for k,v in now['regions'].items() if old.get('regions',{}).get(k)!=v]
    ref=observe(db,b,path,sha,pack(now))
    return dict(evidence=ref,dimensions=[now['width'],now['height']],prior_dimensions=[old.get('width'),old.get('height')],
                tile_size=64,changed_count=len(changed),origins=changed[:128],truncated=len(changed)>128,reused=same,image_tokens=0)
