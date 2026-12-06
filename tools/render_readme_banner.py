#!/usr/bin/env python3
"""Draw the README illustration with Pillow and Lato. Run without arguments to regenerate it."""
import argparse
from functools import lru_cache
import math
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFont

WIDTH, HEIGHT = 880, 254
SCALE = 2
FRAME_MS = 100
FRAMES = 80
OUTPUT = Path(__file__).resolve().parents[1] / 'docs/media/depot-banner.gif'
INK = '#172936'
PAPER = '#fff0d5'
AMBER = '#ffd06b'
MINT = '#94e6d7'


def pixels(points):
    return [(round(x*SCALE), round(y*SCALE)) for x, y in points]


@lru_cache(maxsize=None)
def font(size):
    return ImageFont.truetype('Lato-Bold.ttf',size*SCALE)


class Art:
    def __init__(self, image):
        self.draw = ImageDraw.Draw(image)

    def poly(self, points, fill):
        self.draw.polygon(pixels(points), fill=fill)

    def line(self, points, color, width=1):
        self.draw.line(pixels(points), fill=color, width=round(width*SCALE), joint='curve')

    def shape(self, box, fill, radius=0, outline=None, width=1):
        bounds = pixels((box[:2], box[2:]))
        self.draw.rounded_rectangle(bounds, radius*SCALE, fill=fill, outline=outline, width=width*SCALE)

    def oval(self, x, y, rx, ry, fill, outline=None, width=1):
        self.draw.ellipse(pixels(((x-rx, y-ry), (x+rx, y+ry))), fill=fill, outline=outline, width=width*SCALE)

    def label(self, x, y, text, size, color=PAPER):
        self.draw.text(pixels(((x,y),))[0], text, font=font(size), fill=color, anchor='lt')


def curve(a, b, c, t):
    u = 1-t
    return tuple(u*u*x+2*u*t*y+t*t*z for x,y,z in zip(a,b,c))


def ease(t):
    t = max(0, min(1, t))
    return t*t*(3-2*t)


def backdrop():
    image = Image.new('RGB', (WIDTH*SCALE, HEIGHT*SCALE), '#2a4352')
    art = Art(image)
    for y,color in ((42,'#38525e'),(78,'#45606a'),(113,'#556b70'),(144,'#687676')):
        art.shape((0,y,WIDTH,169),color)
    art.poly([(18,153),(99,121),(157,126),(226,107),(301,143),(393,144),
              (489,118),(577,136),(660,126),(775,144),(880,136),(880,179),(0,179)],'#65736f')

    # The single palm sits behind the wall. Each blade tapers to its own contour.
    art.poly([(778,167),(783,125),(779,91),(765,61),(770,56),(788,90),
              (794,128),(790,168)],'#655245')
    for y in range(87,153,10):
        art.line([(779+(y-87)*.10,y),(789+(y-87)*.035,y+2)],'#a27a55',2)
    crown = (768,62)
    fronds = [((735,29),(697,56)),((737,54),(716,84)),((742,60),(744,104)),
              ((758,23),(732,28)),((774,21),(799,31)),((803,26),(834,56)),
              ((818,53),(842,76)),((803,63),(801,103))]
    for i,(bend,tip) in enumerate(fronds):
        mid=curve(crown,bend,tip,.55)
        upper=[curve(crown,(bend[0],bend[1]-8),tip,j/14) for j in range(15)]
        lower=[curve(crown,(bend[0]+8,bend[1]+12),tip,j/14) for j in range(14,-1,-1)]
        art.poly(upper+lower,('#476b5e','#618470','#7f9a75')[i%3])
        for at in (.44,.58,.71,.82):
            x,y=curve(crown,bend,tip,at)
            art.line([(x,y),(x+(x-crown[0])*.13,y+7)],'#8da181')
        art.line([crown,mid,tip],'#9baa78')
    art.oval(770,64,6,5,'#a48155')

    # A low plaster wall and simple pump-station door define the depot.
    art.poly([(0,112),(698,124),(880,109),(880,180),(0,185)],'#b6916a')
    art.poly([(0,108),(700,120),(880,105),(880,113),(701,128),(0,117)],'#e1c69d')
    art.poly([(0,167),(715,158),(880,165),(880,184),(0,192)],'#907a62')
    for x,top in ((96,111),(312,115),(503,119),(698,120)):
        art.poly([(x,top),(x+8,top+1),(x+12,172),(x,179)],'#cfad85')
        art.poly([(x+8,top+1),(x+14,top+2),(x+17,173),(x+12,172)],'#8c7158')
    art.shape((803,116,862,175),'#514f48',3)
    art.shape((808,122,857,174),'#314550',2)
    for y in range(129,172,6):
        art.line([(812,y),(853,y)],'#587078')
    art.poly([(0,177),(880,169),(880,254),(0,254)],'#38434a')
    art.poly([(0,181),(324,180),(785,171),(880,171),(880,216),(728,211),
              (418,214),(0,234)],'#47555a')
    art.poly([(350,223),(431,217),(880,227),(880,246)],'#51605e')
    art.line([(0,181),(324,180),(785,171),(880,171)],'#dbc5a4',2)
    for points in (
        [(11,213),(140,201),(172,202),(136,207),(40,213)],
        [(425,202),(539,188),(607,188),(570,194),(470,202)],
        [(588,233),(791,221),(824,222),(746,230)],
        [(38,244),(193,228),(218,228),(159,237)],
        [(672,184),(752,178),(790,180),(725,184)],
    ):
        art.poly(points,'#647b80')
        art.line(points[1:3],'#8e9c99')
    rng=random.Random(17)
    for _ in range(310):
        x,y=rng.uniform(0,WIDTH),rng.uniform(184,HEIGHT)
        art.line([(x,y),(x+rng.uniform(1,3.5),y)],
                 rng.choice(('#516167','#414e53','#58676b')))
    for x,y in ((306,229),(350,227),(389,222),(433,214),(475,210),(521,207),
                (568,206),(613,204),(658,202),(703,201),(752,200),(799,199)):
        art.line([(x-8,y),(x+8,y-1)],'#93978a',2)
    return image


def husky(art, x, y, scale, distance):
    def point(u,v):
        return x+scale*u,y+scale*v

    def panel(points,color):
        art.poly([point(u,v) for u,v in points],color)

    art.oval(*point(3,-2),64*scale,8*scale,'#26363e')
    for u in (-37,40):
        wx,wy=point(u,-16)
        art.oval(wx+5*scale,wy-2*scale,19*scale,19*scale,'#293338')
        art.oval(wx,wy,18*scale,18*scale,'#182730')
        art.oval(wx,wy,12*scale,12*scale,'#4c5b5e')
        art.oval(wx,wy,6*scale,6*scale,'#273b43')
        for n in range(8):
            a=n*math.tau/8+distance/17
            tread=[(wx+math.cos(a)*r*scale,wy+math.sin(a)*r*scale) for r in (13,17)]
            art.line(tread,'#647475',2)
    panel([(-65,-31),(-53,-52),(37,-52),(64,-42),(62,-27),(55,-21),
           (50,-36),(25,-37),(19,-28),(-15,-28),(-20,-37),(-50,-38),(-57,-26)],'#e7a832')
    panel([(-53,-52),(-40,-57),(42,-58),(55,-51),(37,-47),(-58,-47)],'#ffe097')
    panel([(38,-47),(55,-51),(64,-42),(62,-28),(49,-30),(49,-39)],'#f7c94c')
    panel([(50,-39),(63,-41),(62,-34),(53,-33)],'#203747')
    art.line([point(60,-40),point(63,-40)],'#fff1cc',2)
    panel([(-35,-53),(-27,-82),(-19,-82),(-22,-53)],'#ffd064')
    panel([(-7,-53),(-3,-82),(5,-82),(7,-53)],'#cb8e28')
    panel([(-36,-85),(12,-85),(14,-81),(-33,-80)],'#ffe5a3')
    art.oval(*point(-26,-86),5*scale,3*scale,PAPER)
    art.oval(*point(6,-86),5*scale,3*scale,PAPER)
    panel([(18,-54),(21,-70),(33,-70),(36,-55)],'#c1c8c3')
    art.oval(*point(28,-71),12*scale,9*scale,'#e5e1cf')
    art.oval(*point(35,-72),4.5*scale,4.5*scale,'#223a45')
    panel([(-64,-33),(-56,-33),(-57,-28),(-65,-28)],'#ff8a63')


def survey(art, x, y, t):
    def poly(points,color):
        art.poly([(x+u,y+v) for u,v in points],color)

    def line(points,color,width=1):
        art.line([(x+u,y+v) for u,v in points],color,width)

    # The dark skids, orange accent and tapered tail match the approved Survey 04 silhouette.
    poly([(29,-9),(78,-11),(94,-17),(88,1),(54,4),(26,10)],'#a6ada9')
    poly([(72,-8),(91,-8),(104,7),(99,13),(86,3)],'#79888b')
    poly([(98,5),(104,7),(99,13),(95,9)],'#ff9a52')
    poly([(-48,9),(-53,0),(-45,-13),(-32,-20),(-6,-25),(18,-21),(37,-9),
          (42,1),(35,14),(13,19),(-19,19),(-39,16)],'#9eaaa9')
    poly([(-53,1),(-42,-11),(-19,-20),(-1,-21),(18,-17),(25,-11),
          (19,-7),(-20,-7),(-43,7)],'#d5d8cb')
    poly([(-50,8),(-30,14),(11,12),(30,5),(36,-4),(42,1),(35,14),
          (13,19),(-19,19),(-39,16)],'#65777a')
    poly([(12,-23),(19,-21),(31,-9),(32,2),(22,13),(17,15),(18,12),
          (27,1),(26,-7)],'#ec8a43')
    poly([(-49,5),(-26,2),(-23,4),(-49,8)],'#ff9a52')
    for i in range(4):
        line([(-16+i*5,-2),(-18+i*5,3)],'#3b535c',2)
    art.oval(x-49,y+8,6,4,'#304953')
    for xoff in (-23,18):
        line([(xoff,16),(xoff+8,31)],'#263943',4)
    line([(-37,28),(-33,32),(36,32),(42,29)],'#263943',4)
    line([(-3,-23),(-3,-31)],'#30414b',5)
    line([(13,-20),(13,-27)],'#4b5f67',4)
    for idx,(u,v) in enumerate(((-3,-31),(13,-27))):
        length=55+13*math.cos(math.tau*2.5*t+idx)
        line([(u-length,v+3),(u,v),(u+length,v-3)],'#d4ddd4',2)
        art.oval(x+u,y+v,5,2,'#596770')


def pulse(art, a, b, progress, color, returning):
    mid = (489,30)
    direction = lambda k: 1-k if returning else k
    path = [curve(a,mid,b,direction(j/30)) for j in range(31)]
    for i in range(0,29,3):
        art.line(path[i:i+2],'#adb297',2)
    for j in range(13,0,-1):
        u=max(0,progress-.016*j)
        art.line([curve(a,mid,b,direction(u)),
                  curve(a,mid,b,direction(u+.017))],color,2 if j>6 else 4)
    px,py=curve(a,mid,b,direction(progress))
    art.oval(px,py,11,11,None,color,2)
    art.oval(px,py,5,5,PAPER)


def render(base, frame):
    t=frame*FRAME_MS/1000
    image=base.copy()
    art=Art(image)
    x=91+252*ease(t/2.0)+439*ease((t-4.4)/2.05)
    y=224-16*ease((t-4.4)/2.05)
    drone_y=94+2.8*math.sin(math.tau*t/4)
    survey(art,614,drone_y,t)
    active = 0 if t < 2.25 else 1 if t < 3.4 else 2 if t < 4.4 else 3
    if active == 3:
        art.line([(373,225),(432,216),(530,211),(665,208),(819,203)],AMBER,3)
    art.shape((365,206,393,236),'#21343f',6,'#bfaa84',1)
    art.label(375,211,'J',20)
    husky(art,x,y,1-.10*ease((t-4.4)/2.05),x-91)
    if active in (1,2):
        start=2.25 if active==1 else 3.4
        duration=1.05 if active==1 else 1.0
        pulse(art,(333,137),(561,drone_y+3),min(1,(t-start)/duration),
              AMBER if active==1 else MINT,active==2)
    if t >= 6.5:
        art.shape((21,19,305,72),'#193b43',10,MINT,1)
        art.oval(48,46,12,12,MINT)
        art.line([(42,46),(47,51),(54,42)],INK,2)
        art.label(72,27,'Route A clear',32,MINT)
    else:
        art.shape((21,19,380,72),'#203743',10,'#667f82',1)
        for i,(label,offset) in enumerate((('Request',32),('Reply',153),('Drive',254)),1):
            selected = i==active
            if selected:
                span = {1:111,2:94,3:98}[i]
                art.shape((offset-4,25,offset+span-5,66),'#35515a',6)
            art.label(offset+5,34,label,25,(AMBER,MINT,AMBER)[i-1] if selected else '#cbd2c6')
        art.poly([(139,43),(146,47),(139,51)],'#9cad9f')
        art.poly([(239,43),(246,47),(239,51)],'#9cad9f')
    return image.resize((WIDTH,HEIGHT),Image.Resampling.LANCZOS)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out',type=Path,default=OUTPUT)
    args=parser.parse_args()
    base=backdrop()
    frames=[render(base,i) for i in range(FRAMES)]
    # Dissolve the foreground back to the initial pose while the depot stays fixed.
    for step in range(1,6):
        i=FRAMES-6+step
        frames[i]=Image.blend(frames[i],frames[0],step/5)
    sheet=Image.new('RGB',(WIDTH*2,HEIGHT*4))
    for j,frame in enumerate(frames[::10]):
        sheet.paste(frame,((j%2)*WIDTH,(j//2)*HEIGHT))
    palette=sheet.quantize(colors=88,method=Image.Quantize.MEDIANCUT)
    frames=[frame.quantize(palette=palette,dither=Image.Dither.NONE) for frame in frames]
    args.out.parent.mkdir(parents=True,exist_ok=True)
    frames[0].save(args.out,save_all=True,append_images=frames[1:],duration=FRAME_MS,loop=0,disposal=1)
    print(f'{args.out} ({args.out.stat().st_size:,} bytes)')


if __name__=='__main__':
    main()
