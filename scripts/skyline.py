# SPDX-License-Identifier: Apache-2.0
"""Original panoramic sky texture for the PVR2 background plane."""
from array import array
from random import Random
import sys


def panorama():
    rng = Random(0xDEC0)
    rand = rng.randrange
    def pack(r,g,b):
        return (min(255,r)>>3)<<11 | (min(255,g)>>2)<<5 | (min(255,b)>>3)
    image = array("H")
    for y in range(480):
        d = min(y,187)
        r,g,b = (7+d*d//565,10+d//6,34+d//3) if y<215 else (22,22,40)
        line = array("H",[pack(r,g,b)])*1024
        if y<180:
            for x in range(535,814):
                dist = (x-677)**2+(y-70)**2
                a = 192 if dist<=315 else 37*660//(dist+240)
                line[x] = pack(r+a*3//2,g+a*5//4,b+a)
        image.extend(line)
    def box(x,y,w,h,color):
        span = array("H",[pack(*color)])*w
        for j in range(max(0,y),min(480,y+h)):
            image[1024*j+x:1024*j+x+w] = span
    for _ in range(450):
        box(rand(1023),rand(150),1,1,(rand(90,210),140,210))
    for layer in range(3):
        x = 0
        while x<994:
            w = rand(9,30)
            y = rand(83+layer*27,160+layer*12)
            f = 3-layer
            box(x,y,w,215-y,(11*f,13*f,28+13*f))
            box(x,y,w,2,(21*f,24*f,33+27*f))
            if not rand(4):
                box(x+3,y-12,2,12,(32,31,60))
                box(x+3,y-12,2,2,(255,70,80))
            for r in range(y+4,210,5):
                for c in range(x+2,x+w-3,5):
                    if rand(5)<3:
                        box(c,r,3,2,rng.choice([(67,67,117),(73,121,173),(252,179,112),(182,121,178)]))
            x += w+rand(0,4)
    if sys.byteorder != "little":
        image.byteswap()
    return image.tobytes()
