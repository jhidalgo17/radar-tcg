"""Public catalogue behaviour with duplicated photos and multiple offers per store."""
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.mark.skipif(not shutil.which("node"), reason="requires Node")
def test_photos_stores_and_median():
    js = (Path(__file__).resolve().parents[1] / "docs/app.js").read_text()
    helpers = js[js.index("function liveOffers("):js.index("function badgesOf(")]
    subprocess.run(["node", "-"], input=helpers + """
const assert = require("node:assert/strict");
const prefs = {stock:true, muted:[]};
const offer = (store,price,image) => ({store,price,image,available:true});
const a = {key:"a", name:"Espeon", offers:[
  offer("s",80,"both.jpg?width=100"), offer("s",90), offer("b",100,"day.jpg"),
  offer("c",110), {...offer("old",5),viejo:true}, {...offer("out",1),available:false}
]};
const b = {key:"b", name:"Umbreon", offers:[offer("s",100,"both.jpg"), offer("b",110,"night.jpg")]};
indexPhotos([a,b]);
assert.equal(imageOf(a),"day.jpg");
assert.equal(imageOf(b),"night.jpg");
assert.equal(storeCount(a),3);
assert.equal(dealPct(a),20);
assert.equal(dealPct(b),0);
assert.equal(dealPct({...a, name:"Modelo por confirmar"}),0);
a.offers[0].price = 6.90;
assert.equal(dealPct(a),0);
prefs.muted = ["b"];
assert.equal(storeCount(a),2);
assert.equal(imageOf(a),"both.jpg?width=100");
""", text=True, check=True)
