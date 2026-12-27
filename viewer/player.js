'use strict';
(() => {
  const el = Object.fromEntries([...document.querySelectorAll('[id]')].map(e => [e.id, e]));
  const {movie, frame, seek, toggle, wipe, gate, divider, rate, deck} = el;
  const ctx = wipe.getContext('2d', {alpha: false});
  const start = -12, end = 299, origin = 6600, fps = 60;
  const clips = {compare:'Compare', wipe:'Pair', scene:'Preview', solo:'Isolated', uhd:'4K/Isolated'};
  const isolated = name => name==='solo' || name==='uhd';
  const phases = [
    [-12,'预备'],[-2,'底部字幕'],[4,'星芒'],[13,'碎片'],[19,'折射'],[23,'分色'],
    [27,'聚合'],[31,'缩放'],[36,'回缩'],[39,'反相'],[41,'反相放大'],[44,'强闪'],
    [45,'横线展开'],[57,'副标题'],[82,'定格'],[242,'菱形消散'],[265,'余光'],[292,'结束']
  ];
  const modes = [...document.querySelectorAll('[data-view]')];
  const jumps = [...document.querySelectorAll('[data-frame]')];
  const clamp = f => Math.min(end, Math.max(start, Math.round(f)));
  const pad = (n,len=2) => String(n).padStart(len,'0');
  const label = n => n < 0 ? '-'+pad(-n) : pad(n,3);
  let mode = 'compare', current = 135, file = '', poster = true, ready = false;
  let resumeAfterLoad = false;
  let zoom = 1, cropX = 0, cropY = 0, drag = null;

  function setDelivery(value) {
    el.delivery.value=value;
    const high=value==='4k';
    for (const a of document.querySelectorAll('[data-asset]')) {
      a.href='output/'+(high?'4K/':'')+a.dataset.asset;
      a.download=high?a.dataset.asset.replace(/(\.[^.]+)$/, '-4K$1'):a.dataset.asset;
    }
  }
  el.delivery.addEventListener('change',()=>{setDelivery(el.delivery.value);el.delivery.blur();});

  function show(f) {
    current = clamp(f);
    if (document.activeElement !== frame) frame.value = label(current);
    seek.value = current;
    const pos = (current-start)/(end-start);
    seek.parentElement.style.setProperty('--fill','calc('+pos*100+'% + '+(6-12*pos)+'px)');
    const src = origin+current;
    const ms = Math.round(src*1000/fps);
    el.timecode.textContent = pad(Math.floor(ms/60000))+':'+pad(Math.floor(ms/1000)%60)+'.'+pad(ms%1000,3);
    el.global.textContent = '#'+src;
    el.phase.textContent = phases.filter(s=>s[0]<=current).at(-1)[1];
    seek.setAttribute('aria-valuetext','F'+label(current)+' '+el.phase.textContent);
    for (let i=0; i<jumps.length; i++) {
      jumps[i].toggleAttribute('data-current',current>=+jumps[i].dataset.frame &&
        current<(i+1<jumps.length?+jumps[i+1].dataset.frame:292));
    }
    el.prev.disabled = current===start;
    el.next.disabled = current===end;
  }

  function paint() {
    if (mode!=='wipe' && !isolated(mode)) return;
    const w=1920/zoom, h=1080/zoom;
    cropX = Math.round(Math.max(0, Math.min(cropX,1920-w)));
    cropY = Math.round(Math.max(0, Math.min(cropY,1080-h)));
    if (isolated(mode)) {
      // Transform the video itself so UHD keeps all of its source samples.
      const transform=zoom===1?'none':`scale(${zoom}) translate(${-100*cropX/1920}%,${-100*cropY/1080}%)`;
      if (movie.style.transform!==transform) movie.style.transform=transform;
      return;
    }
    if (movie.readyState<2 || movie.videoWidth!==3840 || movie.videoHeight!==1080) return;
    const fraction = +divider.value/1000;
    const split = Math.round(fraction*wipe.width);
    // Both full shots always come from ONE decoded presentation timestamp.
    ctx.imageSmoothingEnabled = zoom<4;
    ctx.drawImage(movie,cropX,cropY,w,h,0,0,1920,1080);
    ctx.save();
    ctx.beginPath();
    ctx.rect(split,0,1920-split,1080);
    ctx.clip();
    ctx.drawImage(movie,1920+cropX,cropY,w,h,0,0,1920,1080);
    ctx.restore();
    gate.style.setProperty('--pos',String(fraction*100)+'%');
  }

  function magnify(next,x=.5,y=(isolated(mode)&&zoom===1?660/1080:.5)) {
    const focusX=cropX+x*1920/zoom, focusY=cropY+y*1080/zoom;
    cropX=focusX-960/next;
    cropY=focusY-540/next;
    zoom=next;
    gate.toggleAttribute('data-zoomed',zoom>1);
    el.hint.textContent=zoom>1?'拖动画面平移　·　双击还原':
      isolated(mode)?'双击画面放大　·　空格播放':'拖动分界线对照　·　双击画面放大';
    document.querySelectorAll('[data-zoom]').forEach(btn=>btn.setAttribute('aria-pressed',+btn.dataset.zoom===zoom));
    paint();
  }
  document.querySelectorAll('[data-zoom]').forEach(btn=>btn.onclick=()=>magnify(+btn.dataset.zoom));
  gate.ondblclick=e=>{
    const rect=gate.getBoundingClientRect();
    magnify(zoom>1?1:2,(e.clientX-rect.left)/rect.width,(e.clientY-rect.top)/rect.height);
  };
  gate.onpointerdown=e=>{
    const rect=gate.getBoundingClientRect();
    const distance=Math.abs(e.clientX-rect.left-(+divider.value/1000)*rect.width);
    if(!e.isPrimary) return;
    gate.setPointerCapture(e.pointerId);
    drag={x:e.clientX,y:e.clientY,px:cropX,py:cropY,slide:mode==='wipe'&&(zoom===1||distance<20)};
    gate.onpointermove(e);
  };
  gate.onpointermove=e=>{
    if(!drag||!e.isPrimary) return;
    const rect=gate.getBoundingClientRect();
    if(drag.slide) divider.value=(e.clientX-rect.left)*1000/rect.width;
    else {
      cropX=drag.px-(e.clientX-drag.x)*1920/(rect.width*zoom);
      cropY=drag.py-(e.clientY-drag.y)*1080/(rect.height*zoom);
    }
    paint();
  };
  gate.onlostpointercapture=()=>drag=null;

  function icon() {
    const on = !movie.paused && !movie.ended;
    toggle.querySelector('use').setAttribute('href',on?'#ic-pause':'#ic-play');
    const text = on?'暂停':poster||current>=end?'从头播放':'播放';
    toggle.title = text+' (空格)';
    toggle.setAttribute('aria-label',text);
  }
  function sync() {
    // Select the interior of the requested sample. Never accumulate
    // floating point deltas when dragging or repeatedly stepping.
    if (ready) movie.currentTime = (current-start+.25)/fps;
  }
  function go(n) {
    resumeAfterLoad = false;
    poster = false;
    movie.pause();
    show(n);
    sync();
    icon();
  }
  function play() {
    if (!ready) {
      resumeAfterLoad = !resumeAfterLoad;
      return;
    }
    if (!movie.paused && !movie.ended) {
      movie.pause();
      sync();
      return;
    }
    if (poster || current>=end) {
      poster = false;
      show(start);
      movie.currentTime=0;
    }
    movie.playbackRate = +rate.value;
    movie.play().catch(err=>{if (err.name!=='AbortError') el.error.hidden=false;});
  }
  function load(next) {
    const src=clips[next];
    const change=file!==src;
    const active=!movie.paused || resumeAfterLoad;
    const preserveCrop=isolated(mode)&&isolated(next);
    mode=next;
    el.screen.dataset.mode=next;
    modes.forEach(btn=>btn.setAttribute('aria-pressed',btn.dataset.view===mode));
    const isWipe=mode==='wipe';
    const high=mode==='uhd';
    wipe.hidden=!isWipe;
    gate.hidden=el.zoom.hidden=el.hint.hidden=!(isWipe||isolated(next));
    divider.hidden=!isWipe;
    el.dimensions.textContent=high?'3840 × 2160':'1920 × 1080';
    if (high || mode==='solo') setDelivery(high?'4k':'hd');
    movie.classList.toggle('under',isWipe);
    if (!change) {
      paint();
      return;
    }
    file=src;
    drag=null;
    if (!preserveCrop) {
      movie.style.removeProperty('transform');
      magnify(1);
    } else paint();
    ready=false;
    resumeAfterLoad=active;
    movie.pause();
    el.error.hidden=true;
    if (next==='compare'||isWipe) movie.poster='output/Still.png';
    else movie.removeAttribute('poster');
    movie.src=(isWipe?'viewer/':'output/')+src+'.mp4';
    movie.load();
  }
  movie.addEventListener('loadedmetadata',()=>{
    ready=true;
    sync();
    movie.playbackRate=+rate.value;
    if(resumeAfterLoad) {
      resumeAfterLoad=false;
      play();
    }
  });
  movie.addEventListener('seeked',paint);
  movie.addEventListener('loadeddata',paint);
  movie.addEventListener('error',()=>{el.error.hidden=false;});
  movie.addEventListener('play',icon);
  movie.addEventListener('pause',icon);
  movie.addEventListener('ended',()=>{show(end); icon(); paint();});
  if('requestVideoFrameCallback' in movie) {
    const presented=(now,meta)=>{
      if(!movie.paused&&!movie.seeking) show(start+Math.round(meta.mediaTime*fps));
      paint();
      movie.requestVideoFrameCallback(presented);
    };
    movie.requestVideoFrameCallback(presented);
  } else {
    const tick=()=>{
      if(!movie.paused&&!movie.seeking) {
        show(start+Math.floor(movie.currentTime*fps));
        paint();
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }
  modes.forEach(btn=>btn.addEventListener('click',()=>load(btn.dataset.view)));
  jumps.forEach(btn=>{
    const f=+btn.dataset.frame;
    const small=document.createElement('small');
    small.textContent='F'+label(f);
    btn.append(small);
    btn.addEventListener('click',()=>go(f));
    const dot=document.createElement('i');
    dot.style.left=String((f-start)*100/(end-start))+'%';
    document.querySelector('.dots').append(dot);
  });
  frame.addEventListener('focus',()=>frame.select());
  frame.addEventListener('change',()=>{
    const s=frame.value.trim().replace(/^f/i,'');
    if(/^-?\d+$/.test(s)) go(Number(s));
    frame.value=label(current);
  });
  frame.addEventListener('keydown',e=>{
    if(e.key==='Enter') frame.blur();
    if(e.key==='Escape') {frame.value=label(current);frame.blur();}
  });
  frame.addEventListener('blur',()=>frame.value=label(current));
  divider.addEventListener('input',paint);
  seek.addEventListener('input',()=>go(Number(seek.value)));
  rate.addEventListener('change',()=>{movie.playbackRate=+rate.value;rate.blur();});
  toggle.addEventListener('click',play);
  movie.addEventListener('click',play);
  el.prev.addEventListener('click',()=>go(current-1));
  el.next.addEventListener('click',()=>go(current+1));
  el.restart.addEventListener('click',()=>go(start));
  el.loop.addEventListener('click',()=>{
    movie.loop=!movie.loop;
    el.loop.setAttribute('aria-pressed',movie.loop);
  });
  const fullscreen=()=>document.fullscreenElement?document.exitFullscreen():deck.requestFullscreen();
  el.expand.addEventListener('click',fullscreen);
  document.addEventListener('keydown',e=>{
    if(e.ctrlKey||e.altKey||e.metaKey||e.target===frame||e.target.tagName==='SELECT') return;
    const step=e.shiftKey?10:1;
    switch(e.code) {
      case 'ArrowRight':go(current+step);break;
      case 'ArrowLeft':go(current-step);break;
      case 'Home':go(start);break;
      case 'End':go(end);break;
      case 'Space':if(!e.repeat) play();break;
      case 'KeyF':if(!e.repeat) fullscreen();break;
      default:return;
    }
    e.preventDefault();
  });
  const initial = new URLSearchParams(location.search);
  if (initial.has('f') && /^-?\d+$/.test(initial.get('f'))) {
    current = clamp(+initial.get('f'));
    poster = false;
  }
  show(current);
  load(Object.hasOwn(clips,initial.get('view'))?initial.get('view'):'compare');
  icon();
})();
