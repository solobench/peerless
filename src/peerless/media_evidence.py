"""Pinned local decoders. No provider gets a workspace mount or the visual nonce in text."""
import base64, functools, json, os, secrets, subprocess as sp, tempfile
from pathlib import Path
from .evidence import Refused, digest, pack

STILL={'.png':'png_pipe','.jpg':'jpeg_pipe','.jpeg':'jpeg_pipe','.webp':'webp_pipe'}
MOVIE={'.mov':'mov','.mp4':'mov','.m4v':'mov','.webm':'matroska','.mkv':'matroska'}
FORMATS=STILL|MOVIE

def capability(provider,exe):
    if provider=='antigravity':
        return 'unavailable: no verified inline image transport in headless stream-json'
    opt='--image' if provider=='codex' else '--input-format'
    try:
        st=exe.stat()
        supported=_probe(provider,str(exe),st.st_ino,st.st_mtime_ns,opt)
    except (OSError,sp.SubprocessError):supported=False
    if not supported:return 'unavailable: installed CLI lacks '+opt
    return 'exec --image' if provider=='codex' else 'stream-json image/png base64'

@functools.lru_cache(maxsize=12)
def _probe(p,path,inode,mtime,opt):
    with tempfile.TemporaryDirectory() as td:
        a=sp.run([path]+(['exec'] if p=='codex' else [])+['--help'],cwd=td,
                 env={'PATH':'/usr/bin:/bin','HOME':td,'DISABLE_AUTOUPDATER':'1'},
                 capture_output=True,timeout=10)
    help_text=(a.stdout+a.stderr).decode(errors='replace')
    return a.returncode==0 and opt in help_text and (p=='codex' or 'stream-json' in help_text)

def decode(raw,suffix,frame=None,details=None):
    fmt=FORMATS[suffix]
    if suffix in MOVIE and (type(frame)!=int or not 0<=frame<1000000):
        raise Refused('video requires a zero-based frame, e.g. clip.mp4#frame=24')
    if suffix in STILL and frame is not None:raise Refused('frame selector on still image')
    # The decoder can read a single inert private input. No protocols, playlists, workspace or network.
    with tempfile.TemporaryDirectory() as td:
        source=Path(td).resolve()/'input'
        source.write_bytes(raw)
        policy='''(version 1)(allow default)(deny file-read* file-write* process-exec network*)(allow file-read-metadata)
            (allow sysctl-read mach-lookup)
            (allow process-exec file-read* (subpath "/opt/homebrew") (subpath "/usr/local")
              (literal "/") (subpath "/Library/Apple") (subpath "/System") (subpath "/private/var/db/timezone") (subpath "/private/etc") (subpath "/usr/lib") (subpath "/usr/share")
              (literal "/dev/null") (literal "/dev/urandom") (literal "/private/etc/localtime")
              (literal "/dev/random") (literal '''+json.dumps(str(source))+'))'
        def run(name,*options):
            exe=next((Path(k)/name for k in ('/opt/homebrew/bin','/usr/local/bin') if (Path(k)/name).is_file()),None)
            if not exe:raise Refused('missing decoder '+name)
            args=['/usr/bin/sandbox-exec','-p',policy,str(exe.resolve()),'-v','error','-max_alloc','100000000',
                  '-protocol_whitelist','file,pipe','-f',fmt,'-threads','1','-i',str(source),*options]
            try:r=sp.run(args,cwd=td,env={'HOME':td,'PATH':'/usr/bin:/bin'},stdin=sp.DEVNULL,capture_output=True,timeout=30)
            except (OSError,sp.SubprocessError):raise Refused('isolated decoder unavailable or timed out')
            if r.returncode or not r.stdout:raise Refused('invalid media or frame outside video')
            return r.stdout
        try:
            info=run('ffprobe','-select_streams','v:0','-show_entries','stream=width,height,avg_frame_rate,nb_frames','-of','json')
            stream=json.loads(info)['streams'][0]
            w,h=stream['width'],stream['height']
            if details is not None:details.update(rate=str(stream.get('avg_frame_rate','')),frames=str(stream.get('nb_frames','')))
        except (KeyError,IndexError,ValueError):raise Refused('missing video dimensions')
        if not 0<w*h<=16000000 or max(w,h)>12000:raise Refused('unsafe image dimensions')
        filters=['-vf','select=eq(n\\,'+str(frame)+')'] if frame is not None else []
        data=run('ffmpeg','-map','0:v:0',*filters,'-frames:v','1','-an','-sn','-pix_fmt','rgb24','-threads','1','-f','rawvideo','pipe:1')
        if len(data)!=w*h*3:raise Refused('incomplete frame')
        return w,h,data

# A random number appears only in the new lower margin. No source pixel is overlaid.
DIGITS=[
"01110 10001 10011 10101 11001 10001 01110",
"00100 01100 00100 00100 00100 00100 01110",
"01110 10001 00001 00010 00100 01000 11111",
"11110 00001 00001 01110 00001 00001 11110",
"00010 00110 01010 10010 11111 00010 00010",
"11111 10000 10000 11110 00001 10001 01110",
"00110 01000 10000 11110 10001 10001 01110",
"11111 00001 00010 00100 01000 01000 01000",
"01110 10001 10001 01110 10001 10001 01110",
"01110 10001 10001 01111 00001 00010 01100"]
def seal(decoded):
    import zlib, struct
    w,h,rgb=decoded
    code=''.join(secrets.choice('1234578') for _ in range(5))
    s=min(18,max(5,w//96))
    width=max(w,38*s)
    rows=[b'\0'+rgb[n*w*3:(n+1)*w*3]+b'\xff'*(width-w)*3 for n in range(h)]
    for i in range(-1,9):
        mask='00'.join(DIGITS[int(ch)].split()[i] if 0<=i<7 else '00000' for ch in code)
        row=b''.join((b'\0' if digit=='1' else b'\xff')*(3*s) for digit in mask)
        left=(width-len(mask)*s)//2
        rows+=[b'\0'+b'\xff'*(3*left)+row+b'\xff'*(3*(width-left-len(mask)*s))]*s
    def chunk(tag,body):
        return struct.pack('>I',len(body))+tag+body+struct.pack('>I',zlib.crc32(tag+body))
    def encode():
        yield b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',width,len(rows),8,2,0,0,0))
        body=zlib.compress(b''.join(rows),6)
        if len(body)>4900000:
            # PNG Sub filter for photographic images.
            def sub(row):
                return b'\1'+row[1:4]+bytes((a-b)&255 for a,b in zip(row[4:],row[1:]))
            body=zlib.compress(b''.join(map(sub,rows)),6)
        yield chunk(b'IDAT',body)
        yield chunk(b'IEND',b'')
    png=b''.join(encode())
    if len(png)>5000000:raise Refused('lossless image exceeds 5 MB delivery limit')
    return dict(png=png,code=code,sha256=digest(png),pixels=[w,h],estimate=(width*len(rows)+699)//700)

def attach(p,images,args,d,msg):
    if not images:return msg
    if p=='codex':
        for i,item in enumerate(images):
            path=d/('visual-%d.png'%i)
            with path.open('xb') as stream:stream.write(item['png'])
            if digest(path.read_bytes())!=item['sha256']:raise Refused('attachment failed integrity check')
            args.extend(['--image',str(path)])
        return msg
    if p!='claude':raise Refused('unverified attachment transport')
    args+=['--input-format','stream-json']
    blocks=[dict(type='image',source=dict(type='base64',media_type='image/png',data=base64.b64encode(i['png']).decode('ascii'))) for i in images]
    blocks.append(dict(type='text',text=msg))
    return pack(dict(type='user',message=dict(role='user',content=blocks)))+'\n'
