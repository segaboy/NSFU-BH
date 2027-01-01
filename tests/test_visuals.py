"""Board texture layout, cache integrity and full-lock driving regression."""
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/folder) for folder in ("scripts","tests")]
import replay
try:
    import numpy as np
    import visuals
except ModuleNotFoundError as e:
    if e.name not in ("numpy","PIL"):
        raise
    visuals=None


@unittest.skipUnless(visuals,"retail asset tools require NumPy and Pillow")
class TextureTests(unittest.TestCase):
    def test_pages(self):
        pairs=[(bytes([i+1])*65536,bytes([i+11])*512) for i in range(6)]
        data=visuals.surface(pairs)
        self.assertEqual(len(data),1048576)
        for i,(x,y,c) in enumerate(visuals.PAGES):
            for row in (0,127,255):
                pos=(row+y)*2048+2*x
                self.assertEqual(data[pos:pos+256],pairs[i][0][:256])
            self.assertEqual(data[c*2048:c*2048+512],pairs[i][1])
        for y in range(480):
            self.assertFalse(any(data[2048*y:2048*y+1280]))
        for bad in (pairs[:-1],pairs[:-1]+[(bytes(10),bytes(512))]):
            with self.assertRaises(ValueError):
                visuals.surface(bad)

    def test_palettes_below_the_picture(self):
        pairs=[(bytes([i+1])*65536,b"" if 0<i<4 else bytes([i+11])*512) for i in range(6)]
        below=np.random.default_rng(1).bytes(1280*visuals.city.ROWS)
        data=visuals.surface(pairs,below)
        self.assertEqual(b"".join(data[2048*y:2048*y+1280] for y in range(480,480+visuals.city.ROWS)),below)
        # The road, the lights and the instruments keep theirs. The picture and the rest are empty.
        self.assertEqual([y for y in range(512) if any(data[2048*y:2048*y+1280])],[*range(480,501),504,511])
        self.assertEqual({data[2048*y:2048*y+512] for y in (500,504,511)},{bytes([i+11])*512 for i in (0,4,5)})

    def test_saturn(self):
        view=dict(lights=[[18,58],[158,58]],exhaust=[[132,89]])
        frames=b"".join(bytes([i+1])*36608 for i in range(11))
        vram=visuals.saturn(frames,dict(views=[view]*11))
        self.assertEqual(len(vram),524288)
        self.assertEqual(vram[4096:4096+len(frames)],frames)
        self.assertEqual(struct.unpack_from("<8h",vram,2048+10*16),(18,58,158,58,132,89,-256,-256))
        self.assertFalse(any(vram[:2048]))
        with self.assertRaises(ValueError):
            visuals.saturn(frames[:-1],dict(views=[view]*11))

    def test_glow_edges(self):
        # VDP1 replaces the picture, so a dark pixel in a glow draws a dark ring.
        vram=visuals.saturn()
        for offset,width,height,least in ((0x64000,48,24,20),(0x65000,48,24,31),(0x66000,48,24,26),(0x67000,32,48,31)):
            texels=struct.unpack_from(f"<{width*height}H",vram,offset)
            covered=[t for t in texels if t]
            self.assertTrue(all(max(t&31,t>>5&31,t>>10&31)>=least for t in covered),hex(offset))
            self.assertTrue(width*height//8<len(covered)<width*height*3//4,hex(offset))
            for corner in (0,width-1,width*(height-1),width*height-1):
                self.assertEqual(texels[corner],0)

    def test_cache_damage_and_invalidation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            lib=visuals.Library(p,p/"cache")
            (p/"sample").write_bytes(b"first")
            key=lib.key(["sample"])
            self.assertEqual(lib.cached("x",key,lambda:(b"ok",{})),b"ok")
            self.assertEqual(lib.cached("x",key,lambda:self.fail("cache missed")),b"ok")
            (lib.cache/(key+".dat")).write_bytes(bytes(64))
            self.assertEqual(lib.cached("x",key,lambda:(b"fixed",{})),b"fixed")
            (p/"sample").write_bytes(b"changed")
            self.assertNotEqual(visuals.Library(p,p/"cache").key(["sample"]),key)


@unittest.skipUnless(visuals,"retail asset tools require NumPy and Pillow")
class SceneryTests(unittest.TestCase):
    def test_streets_of_a_reused_package_can_be_converted_again(self):
        import converted
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            (root/"garage").mkdir()
            (root/"checksums.json").write_text("{}")
            (root/"garage/index.json").write_text(json.dumps(dict(board="idea0002-full-v16")))
            with mock.patch.object(visuals,"Library") as library:
                streets=converted.Previous(root,"data","cache").course(1008)
            library.assert_called_once_with("data","cache",ta=True,vdp2=True)
            library.return_value.course.assert_called_once_with(1008)
            self.assertIs(streets,library.return_value.course.return_value)

    def test_and_their_roads_with_them(self):
        """Only the game's files have the ramps, so an old package gives its road away together with its scenery."""
        import converted
        import reuse_garage
        import test_convert as files
        with tempfile.TemporaryDirectory() as folder:
            root,data,out=(Path(folder).resolve()/name for name in ("old","data","out"))
            for path in (root/"garage",root/"diagnostics",data/"Tracks",out):
                path.mkdir(parents=True)
            (root/"checksums.json").write_text("{}")
            (root/"garage/index.json").write_text(json.dumps(dict(board="idea0002-full-v16")))
            for name in ("course.h","car.h","course.manifest.json","powertrain.json","radar.h","rear_art.h","art.json"):
                (root/"diagnostics"/name).write_text("old")
            marks=((b"ForwardStartLine",104),(b"ForwardFinishLine",904),(b"BackwardStartLine",880),(b"BackwardFinishLine",160))
            (data/"Tracks/TRACKB1102.lzc").write_bytes(files.street(*marks,ground=((-100,400,0,0),(400,440,0,8),(460,1200,5,5))))
            for name in visuals.convert.world(1102):
                (data/name).write_bytes(files.lamps())
            with mock.patch.object(visuals,"headers") as headers:
                rows,meta=visuals.route(data,1102,out)
                headers.assert_called_once_with(data,1102,out,ta=True)
                self.assertEqual((meta["course"],meta["jumps"],len(rows)),("1102",[[37,42,45,160]],136))
                # What is not near the jump is the same road as in the old package.
                old=[(bend,max(-55,min(55,rise)),*more) for bend,rise,*more in rows]
                self.assertEqual(reuse_garage.moved(old,rows,meta),0)
                old[20]=(9,*old[20][1:])
                self.assertEqual(reuse_garage.moved(old[:-2],rows,meta),3)
                for source in (None,data):
                    with mock.patch.object(converted.convert,"convert",side_effect=lambda path,game: path.write_text("new")):
                        converted.Previous(root,source,out).headers(out)
                    self.assertEqual((out/"course.h").read_text(),"new" if source else "old")
                self.assertEqual(headers.call_args_list[1:],[mock.call(data,1001,out,ta=True)])

    def test_an_older_city_says_where_its_pictures_are(self):
        import converted
        # Two sectors, one with more panels than the street program draws. The second one is of 0.17.
        old=bytearray(2*580)
        for at,pages in ((0,[0,1,2]*4),(580,[0xe2012345,0xe2200000])):
            struct.pack_into("<I",old,at,len(pages))
            for i,page in enumerate(pages):
                struct.pack_into("<I32s",old,at+4+36*i,page,bytes([i+1]*32))
        new=converted._looks(bytes(old))
        self.assertEqual(len(new),len(old))
        # Palette rows 501 to 503 and the pages at x = 768 and 896, and below the first one.
        looks=[501<<22|0x8c,502<<22|0x8e,503<<22|0x9c]
        for at,windows,pages in ((0,[0xe2000000]*10,[0,1,2]*3+[0]),(580,[0xe2012345,0xe2200000],[0,2])):
            self.assertEqual(struct.unpack_from("<I",new,at)[0],len(pages))
            for i,(window,page) in enumerate(zip(windows,pages)):
                self.assertEqual(struct.unpack_from("<I32s",new,at+4+36*i),(window,bytes([i+1]*32)))
            # The street program changes the first ones on the way, and the second ones stay.
            for place in 364,404:
                self.assertEqual(struct.unpack_from("<10I",new,at+place),(*(looks[page] for page in pages),*[0]*(10-len(pages))))
            self.assertFalse(any(new[at+444:at+580]))
        struct.pack_into("<I",old,4,3)
        with self.assertRaises(ValueError):
            converted._looks(bytes(old))


@unittest.skipUnless(os.environ.get("NSFU_TEST_V15"),"requires local v15 package")
class DriveTests(unittest.TestCase):
    def test_steering_and_devices(self):
        pkg=Path(os.environ["NSFU_TEST_V15"])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"turns"
            # Both stops previously sampled outside the eleven-frame bank.
            run=replay.run(pkg,out,7.55,"drive","stats")
            m=json.loads((out/"result.json").read_bytes())
            self.assertEqual(run["late"],0)
            self.assertEqual(run["state"]["fault"],0)
            self.assertEqual(run["video"]["native_width"],640)
            self.assertEqual(run["video"]["native_height"],480)
            self.assertEqual(run["master_count"],39)
            v=m["devices"]["saturn.vdp1"]
            self.assertEqual(v["swaps"],run["frames"])
            self.assertGreater(v["visible_pixels"],run["frames"]*5000)
            self.assertGreater(m["memory_banks"]["saturn.work_ram_low_1m"]["reads"],0)
            self.assertGreater(m["devices"]["sega32x.vdp_315_5781"]["swaps"],0)
            self.assertGreater(m["devices"]["ps1.gpu"]["triangles"],run["frames"]*100)
            self.assertEqual(m["devices"]["dreamcast.pvr2_clx2"]["frames"],run["frames"])
