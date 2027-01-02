import test from "node:test";
import assert from "node:assert/strict";
import {reviewFilmDoc,openStory} from "../../web/js/kling45_post.mjs";
import {storyboard} from "../../web/js/kling45_story_ui.mjs";

function takeList() {
    return {title:"A crossing",target:10,segments:[
        {id:"P01",goal:"Lower the bridge",enter:"Lifted",exit:"Lowered",limit:2,seconds:6,takes:[]},
        {id:"P02",goal:"Cross",enter:"Lowered",exit:"Across",seconds:4,depends_on:["P01"],takes:[]}
    ]};
}

test("Story take ledger: first pass only; dependencies, unknown orders and repeats are not invitations to retry",()=>{
    const d=takeList(), rows=d.segments[0].takes;
    assert.match(reviewFilmDoc(d).rows[1],/禁止抢拍/);
    rows.push({id:"A",state:"unknown",task:"offline-receipt"});
    assert.match(reviewFilmDoc(d).rows[0],/禁止重投/);
    rows.push({id:"B",state:"received"});
    assert.throws(()=>reviewFilmDoc(d),/后续/);
    rows.pop();
    rows[0]={id:"A",state:"reviewed",length:6,keep:[[0,2],[3,6]]};
    assert.doesNotMatch(reviewFilmDoc(d).rows[1],/禁止抢拍/);
    rows.push({id:"B",state:"reviewed",length:4,keep:[[0,4]]});
    assert.throws(()=>reviewFilmDoc(d),/缺前条/);
    rows[0].pickup={at:[2,3],seconds:4,why:"missing contact",change:"show catch",preserve:"face"};
    assert.match(reviewFilmDoc(d).rows[0],/不补拍/);
    rows[1].keep=[[0,2],[1,3]];
    assert.throws(()=>reviewFilmDoc(d),/重叠/);
    rows[1].keep=[[0,5]];
    assert.throws(()=>reviewFilmDoc(d));
    rows[1].keep=[[0,3]];
    rows[1].pickup=rows[0].pickup;
    assert.match(reviewFilmDoc(d).rows[0],/上限/);
    rows.push({id:"C"});
    assert.throws(()=>reviewFilmDoc(d),/上限/);
});

test("Story cut ledger: half-open frame coordinates, exact source offsets and protected ranges",()=>{
    const d={frames:240,fps:24,sources:{a:242,b:240},cuts:[
        {key:"1",source:"a",src:2,end:122,dst:0,out:120},
        {key:"2",source:"b",src:0,end:120,dst:120,out:240}
    ],protect:[{name:"hold",source:"a",at:[20,120],src:22}]};
    assert.equal(reviewFilmDoc(d).seconds,10);
    assert(reviewFilmDoc(d,11).notes.some(x=>x.includes("版本")));
    d.protect[0].src++;
    assert.throws(()=>reviewFilmDoc(d),/保护区/);
    d.protect[0].src--;
    d.protect[0].at[1]++;
    assert.throws(()=>reviewFilmDoc(d),/跨源/);
    d.protect=[];
    d.cuts[1].dst=120.5;
    assert.throws(()=>reviewFilmDoc(d),/整数/);
    d.cuts[1].dst=121; d.cuts[1].src=1;
    assert.throws(()=>reviewFilmDoc(d),/断档/);
});

test("Story voice guide: declarations are required, no overlapping lines or premature SRT",()=>{
    const d={seconds:15,direction:"quiet",no_speech:[[0,3]],roles:[{name:"A",voice:"soft"}],
        cues:[{at:1,fx:"water"},{at:3,end:4.25,who:"A",say:"继续走。"}]};
    assert.equal(reviewFilmDoc(d).srt,null);
    d.listened=true;
    assert.equal(reviewFilmDoc(d).srt,"1\n00:00:03,000 --> 00:00:04,250\n继续走。\n");
    d.roles[0].file="local-voice.wav";
    assert.throws(()=>reviewFilmDoc(d),/授权/);
    d.roles[0].rights="own";
    d.cues[1].at=2.995;
    assert.throws(()=>reviewFilmDoc(d),/禁人声/);
    d.cues[1].at=3;
    d.cues.push({at:4,end:6,who:"A",say:"等等"});
    assert.throws(()=>reviewFilmDoc(d),/冲突/);
    d.cues[2].at=4.25;
    assert.match(reviewFilmDoc(d).srt,/2\n00:00:04,250/);
    d.cues[2].who="B";
    assert.throws(()=>reviewFilmDoc(d),/未定义/);
    assert.throws(()=>reviewFilmDoc({...d,cues:[{at:3,fx:"rain"}]}),/缺少/);
});

test("Story mix: no implied speech-free track, no doubled voices, no forbidden dialogue windows",()=>{
    const d={seconds:12,no_speech:[[0,2]],sources:{k:"take.wav",f:"room.wav"},clips:[
        {source:"k",at:[2,6],track:"dialogue",in:0,why:"production sound"},
        {source:"f",at:[0,12],track:"space",in:0,why:"ambience"}
    ]};
    assert.throws(()=>reviewFilmDoc(d),/speech_free/);
    d.clips[1].speech_free=true;
    assert.equal(reviewFilmDoc(d).rows.length,2);
    d.clips[1].track="dialogue";
    assert.throws(()=>reviewFilmDoc(d),/双重人声|禁人声/);
    d.clips[1].at=[5,8];
    assert.throws(()=>reviewFilmDoc(d),/双重人声/);
    d.clips[1].at=[6,12]; d.clips[1].fade=[3,4];
    assert.throws(()=>reviewFilmDoc(d),/淡入淡出/);
    assert.throws(()=>reviewFilmDoc({...d,cues:[]}),/单独/);
    assert.throws(()=>reviewFilmDoc([]));
});

function movie() {
    const segments=takeList().segments.map((s,i)=>{
        const begin=i===0?0:6, at=[begin,begin+s.seconds];
        return {part:i+1,prompt:s.goal,story:{id:s.id,at,enter:s.enter,exit:s.exit},
            settings:{delivery_seconds:s.seconds,offset:begin,duration:s.seconds,keep_window:[0,s.seconds],shot_count:1},
            shots:[{number:1,action:s.goal,camera:"",sound:"",delivery:[0,s.seconds],full_delivery:at.slice()}]};
    });
    return {version:1,segments,active_part:2,total_seconds:10,
        film:{title:"A crossing",shooting:takeList(),post:{voice_policy:"silent",dialogue_windows:[]},
            turnsheet:{duration:10,question:"Can we cross?",answer:"Yes.",events:[
                {id:"e1",start:0,end:6,action:"Turn the wheel",result:"Down"},
                {id:"e2",start:6,end:10,action:"Cross",result:"Safe",after:["e1"]}
            ]}}};
}

test("Reopen local story: validate both clocks and IDs, no stale prompt replacement or fabricated timing",()=>{
    const d=movie(), before=structuredClone(d);
    assert.match(storyboard(openStory(d)),/6–10s  \|  0–4s  \|  Cross/);
    assert.deepEqual(d,before);
    for(const change of [
        d=>d.active_part=0,d=>d.segments[1].story.id="../bad", d=>d.segments[1].shots[0].full_delivery[0]=5,
        d=>d.segments[1].settings.shot_count=2, d=>d.film.turnsheet.events[0].end=7,
        d=>delete d.segments[1].prompt,d=>d.version=9,d=>d.film.post.dialogue_windows=[{part:3,shot:1}]
    ]) {
        const temp=movie();
        change(temp);
        assert.throws(()=>openStory(temp));
    }
});
