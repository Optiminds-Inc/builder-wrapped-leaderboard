/* Shared standalone + leaderboard renderer. All drawing and QR generation are offline. */
(() => {
  "use strict";
  const board = "https://rook.build/wrapped/";
  // Fixed URL only. The matrix contains no user data or identifiers.
  const qr = ["00000000000000000000000000000", "00000000000000000000000000000", "00111111101001111000111111100", "00100000100110010000100000100", "00101110100010110100101110100", "00101110100000111110101110100", "00101110100101011010101110100", "00100000100010111000100000100", "00111111101010101010111111100", "00000000001011010000000000000", "00110110100111101010100000100", "00000111011100100100011111000", "00011100100011010110000100100", "00100101010110001000000111100", "00111101100100100100100000100", "00100110011101110110001001000", "00110110100010100111001111100", "00101111001010001111010110100", "00110111101101110111111011000", "00000000001100000010001011000", "00111111100011011010101000100", "00100000100100010110001001000", "00101110101000101111111000000", "00101110101011000001100001100", "00101110100111101011001111100", "00100000101011100001011011100", "00111111101001000110000100100", "00000000000000000000000000000", "00000000000000000000000000000"];
  const color = { bg: "#0c0d0c", paper: "#f5f2e8", muted: "#aaa99e", line: "#383a34", lime: "#d2fa91" };
  const {bg, paper, muted, line, lime} = color;
  const number = v => v.toLocaleString("en-US");
  const compact = n => {
    for (const [unit, suffix] of [[1e12,"T"],[1e9,"B"],[1e6,"M"],[1e3,"K"]]) {
      if (n >= unit) return +(n / unit).toFixed(2) + suffix;
    }
    return number(n);
  };
  const showDate = iso => new Date(iso+"T00:00:00Z").toLocaleDateString("en-US",
      {month:"short", day:"numeric", timeZone:"UTC"});
  function timeline(data) {
    const days = Object.keys(data.days).sort();
    const peak = days.reduce((a,b) => data.days[b] > data.days[a] ? b : a);
    const months = Array(12).fill(0);
    const milestones = [];
    let target = 1000;
    let cumulative = 0, half = null, streak = 0, longest = 0, previous = 0;
    for (const day of days) {
      const ms = Date.parse(day);
      streak = ms - previous === 86400000 ? streak + 1 : 1;
      previous = ms;
      longest = Math.max(streak, longest);
      months[+day.slice(5,7)-1] += data.days[day];
      cumulative += data.days[day];
      if (!half && cumulative >= data.tokens/2) half = day;
      while (cumulative >= target) {
        milestones.push([day, target]);
        target *= 10;
      }
    }
    return {days, peak, half, longest, months, milestones};
  }
  function socials(data) {
    if (data.anonymous) return [];
    const links = [];
    if (typeof data.x === "string" && /^[A-Za-z0-9_]{1,15}$/.test(data.x)) {
      links.push(["X", data.x, "https://x.com/" + data.x]);
    }
    if (typeof data.tiktok === "string" && data.tiktok.length >= 2 && data.tiktok.length <= 24 &&
        /^[A-Za-z0-9_]+(?:[.][A-Za-z0-9_]+)*$/.test(data.tiktok)) {
      links.push(["TikTok", data.tiktok, "https://www.tiktok.com/@" + data.tiktok]);
    }
    return links;
  }

  function avatarURL(value) {
    return typeof value === "string" && value.length <= 16384 && value.length % 4 === 0 &&
      /^\/9j\/[A-Za-z0-9+/]+={0,2}$/.test(value) ? "data:image/jpeg;base64," + value : null;
  }

  async function photo(data) {
    const src = !data.anonymous && avatarURL(data.avatar);
    if (!src) return null;
    const img = new Image();
    img.src = src;
    try {
      await img.decode();
      return img.naturalWidth === 160 && img.naturalHeight === 160 ? img : null;
    } catch { return null; }
  }

  function drawQR(c, x, y) {
    // Keep four clear modules on every side, including the matrix padding.
    const unit = 6, size = (qr.length + 4) * unit;
    const ink = "#070f0a";
    const midX = x+size/2, midY = y+size/2;
    c.save();
    const aura = c.createRadialGradient(midX,midY,26,midX,midY,179);
    aura.addColorStop(0, "#c1ff6b57");
    aura.addColorStop(.51, "#c1ff6b26");
    aura.addColorStop(1, "#b0fe7400");
    c.fillStyle = aura;
    c.fillRect(midX-180,midY-180,360,360);
    c.strokeStyle="#d2fa915c";
    c.lineWidth=1.4;
    for (const theta of [-.76,.76]) {
      c.beginPath();
      c.ellipse(midX,midY,150,78,theta,0,Math.PI*2);
      c.stroke();
    }
    // Translucent lime on charcoal keeps the QR in normal scanner polarity.
    const glow = c.createLinearGradient(x,y,x+size,y+size);
    glow.addColorStop(0,"#c1ff81a8");
    glow.addColorStop(.52,"#dbff9cc9");
    glow.addColorStop(1,"#adff7888");
    c.beginPath();
    c.roundRect(x,y,size,size,36);
    c.fillStyle=glow;
    c.fill();
    c.strokeStyle="#dcffb2a6";
    c.stroke();
    const finders = [[2,2],[20,2],[2,20]];
    const point = (v,base) => base + (v+2)*unit;
    c.fillStyle=ink;
    c.strokeStyle=ink;
    c.lineJoin="round";
    c.lineCap="round";
    qr.forEach((row, j) => [...row].forEach((bit, i) => {
      if (bit !== "1" || finders.some(([a,b]) => i>=a && i<a+7 && j>=b && j<b+7)) return;
      const px = point(i+.5,x), py = point(j+.5,y);
      c.beginPath();
      c.arc(px,py,unit*.497,0,Math.PI*2);
      c.fill();
      c.lineWidth=unit*.975;
      c.beginPath();
      if (row[i+1]==="1") { c.moveTo(px,py); c.lineTo(px+unit,py); }
      if (qr[j+1]?.[i]==="1") { c.moveTo(px,py); c.lineTo(px,py+unit); }
      c.stroke();
    }));
    for (const [i,j] of finders) {
      const a = point(i,x), b = point(j,y);
      c.lineWidth=unit;
      c.beginPath();
      c.roundRect(a+unit/2,b+unit/2,6*unit,6*unit,.01);
      c.stroke();
      c.beginPath();
      c.arc(a+3.5*unit,b+3.5*unit,1.52*unit,0,Math.PI*2);
      c.fill();
    }
    c.restore();
  }

  function paint(canvas, data, mode = "month", avatar = null) {
    const detail = !!data.days;
    const h = detail ? 1540 : 1160;
    canvas.width = 1200; canvas.height = h;
    const c = canvas.getContext("2d");
    const left = 68, right = 1132, width = right-left;
    const serif = '"Times New Roman", Georgia, serif';
    const sans = '"Helvetica Neue", Arial, sans-serif';
    const mono = 'Menlo, "Courier New", monospace';
    function txt(s,x,y,size,fill=paper,font=sans,weight="400",align="left",max=width) {
      c.fillStyle=fill; c.textAlign=align; c.font=weight+" "+size+"px "+font;
      c.fillText(String(s),x,y,max);
    }
    function stroke(x,y,x2,y2,col=line,w=1) {
      c.strokeStyle=col; c.lineWidth=w; c.beginPath(); c.moveTo(x,y); c.lineTo(x2,y2); c.stroke();
    }
    function star(x,y,r,col=paper) {
      c.beginPath(); c.fillStyle=col; c.moveTo(x,y-r);
      for(let i=0;i<4;i++) {
        const a=i*Math.PI/2;
        c.quadraticCurveTo(x,y,x+r*Math.cos(a),y+r*Math.sin(a));
      }
      c.fill();
    }
    function orbital(x,y,scale) {
      c.save(); c.translate(x,y); c.scale(scale,scale*.85); c.rotate(-.4);
      for(let i=0;i<96;i++) {
        const a=Math.PI*i/96;
        c.beginPath(); c.strokeStyle=i%3 ? "#d2d1c6a0" : "#f5f2e8";
        c.lineWidth=1.3;
        c.ellipse(0,0,179+46*Math.sin(4*a+.7)+12*Math.sin(8*a),115+29*Math.cos(4*a+1.4),a,0,Math.PI*2);
        c.stroke();
      }
      c.restore();
      star(x,y,23*scale,lime); star(x+162*scale,y-139*scale,9*scale);
      star(x-151*scale,y+133*scale,7*scale);
    }
    c.fillStyle=bg; c.fillRect(0,0,1200,h);
    for (let i=0;i<24;i++) {
      const a=i*Math.PI/12;
      stroke(left+21+7*Math.cos(a),80+7*Math.sin(a),left+21+22*Math.cos(a),80+22*Math.sin(a),paper,2.5);
    }
    txt("BUILDER WRAPPED",130,91,30,paper,sans,"700");
    txt(data.demo ? "DEMO   /   "+data.year : data.year+"    /    CODING TOKENS",right,90,25,muted,mono,"400","right");
    stroke(left,132,right,132);
    orbital(detail ? 934 : 924, detail ? 327 : 432, detail ? .83 : .95);
    const handles = socials(data).map(([network,handle]) => network+" @"+handle).join("   ·   ");
    const radius = detail ? 58 : 75;
    const portrait = !data.anonymous && avatar;
    const nameX = portrait ? left + radius*2 + 27 : left-3;
    const center = detail ? 221 : 272;
    if (portrait) {
      c.save();
      c.beginPath();
      c.arc(left+radius,center,radius,0,Math.PI*2);
      c.clip();
      c.drawImage(portrait,left,center-radius,radius*2,radius*2);
      c.restore();
      c.beginPath();
      c.arc(left+radius,center,radius-1,0,Math.PI*2);
      c.lineWidth=2;
      c.strokeStyle="#d2fa9180";
      c.stroke();
    }
    const nameSize = (detail ? 120 : 142) - (handles ? 27 : 0);
    txt(data.name || "My year", nameX, center+(handles ? 7 : nameSize*.31),
      nameSize,paper,serif,"italic 400","left",730-nameX);
    if (handles) txt(handles,nameX,center+(detail?51:59),24,muted,sans,"500","left",720-nameX);
    txt(compact(data.tokens),left-6,detail?427:490,detail?160:178,lime,sans,"600","left",detail?650:570);
    txt(number(data.tokens)+" tokens",left,detail?493:562,34,paper,mono,"400","left",620);
    c.save();
    c.translate(0,545);
    c.scale(1,.96);
    c.translate(0,-545);
    if(detail) {
      const t=timeline(data);
      stroke(left,545,right,545);
      txt(mode==="month" ? "MONTHLY TOKENS" : mode==="calendar" ? "ACTIVITY" : "DAILY TOKENS",left,603,24,paper,mono);
      txt(t.days.length+" active days   /   "+t.longest+"-day best streak",right,603,24,muted,mono,"400","right",670);
      const base=858, label=902, height=186, max=Math.max(...t.months);
      const peakIndex=t.months.indexOf(max);
      const names="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(" ");
      for (let i=0;i<12;i++) {
        const x=left+width*(i+.5)/12;
        txt(names[i],x,label,22,i===peakIndex && mode==="month"?lime:muted,mono,"400","center");
        if (mode!=="month") continue;
        const n=t.months[i], dy=height*n/max;
        c.fillStyle=i===peakIndex?lime:paper;
        if(n) {
          c.fillRect(x-31,base-Math.max(dy,2),62,Math.max(dy,2));
          txt(compact(n),x,base-dy-14,20,i===peakIndex?lime:paper,mono,"400","center",85);
        } else txt("·",x,base-9,24,muted);
      }
      if(mode==="day") {
        const start=Date.UTC(data.year,0,1), end=Date.UTC(data.year+1,0,1);
        const step=width*86400000/(end-start);
        for(const day of t.days) {
          const x=left+width*(Date.parse(day)-start)/(end-start);
          const dy=height*data.days[day]/data.days[t.peak];
          c.fillStyle=day===t.peak?lime:paper;
          c.fillRect(x,base-Math.max(dy,1),day===t.peak?4:step*.8,Math.max(dy,1));
        }
        txt(showDate(t.peak)+"   "+compact(data.days[t.peak]),left,658,23,lime,mono);
      }
      if (mode==="calendar") {
        const start=Date.UTC(data.year,0,1), end=Date.UTC(data.year+1,0,1);
        const offset=(new Date(start).getUTCDay()+6)%7;
        const cols=Math.ceil(((end-start)/86400000+offset)/7);
        const step=width/cols;
        const shades=["#242720","#425534","#65864c","#89b662","#a9d77a",lime];
        const counts=Object.values(data.days).sort((a,b)=>a-b);
        const cuts=[.2,.4,.6,.8].map(q=>counts[Math.floor((counts.length-1)*q)]);
        txt("MON – SUN    /    UTC",left,674,21,muted,mono);
        txt("LESS",right-241,674,20,muted,mono,"400","right");
        shades.forEach((shade,i)=>{
          c.fillStyle=shade;
          c.fillRect(right-225+25*i,656,20,20);
        });
        txt("MORE",right,674,20,muted,mono,"400","right");
        for(let ms=start,i=offset;ms<end;ms+=86400000,i++) {
          const iso=new Date(ms).toISOString().slice(0,10);
          if(iso>data.through) break;
          const n=data.days[iso]||0;
          const x=left+step*Math.floor(i/7),y=705+(i%7)*step;
          const index=n ? 1+cuts.filter(q=>n>=q).length : 0;
          c.fillStyle=shades[index];
          c.fillRect(x,y,step-3,step-3);
          if(iso===t.peak) {
            c.strokeStyle=paper; c.lineWidth=3;
            c.strokeRect(x-1,y-1,step-1,step-1);
          }
        }
      }
      stroke(left,base+1,right,base+1,"#6e7066");
      c.save(); c.translate(0,-23);
      const points = [["FIRST RECORD",showDate(t.days[0])],["HALFWAY",showDate(t.half)],["PEAK DAY",showDate(t.peak)+"  ·  "+compact(data.days[t.peak])]];
      points.forEach(([key,val],i)=>{
        const x=left+[0,326,632][i];txt(key,x,982,21,muted,mono);
        txt(val,x,1031,36,paper,sans,"500","left",i===2?430:284);
      });
      stroke(left,1072,right,1072);
      function split(title,items,x) {
        txt(title,x,1125,22,muted,mono);
        const list=items.length<=4?items:[...items.slice(0,3),["Other",items.slice(3).reduce((s,v)=>s+v[1],0)]];
        list.forEach(([key,val],i)=>{
          const y=1176+41*i;
          const pct=100*val/data.tokens;
          txt(key,x,y,26,paper,sans,"500","left",336);
          txt(pct<.1?"<0.1%":pct.toFixed(1)+"%",x+480,y,24,i?paper:lime,mono,"400","right");
        });
      }
      split("TOOLS",data.tools,left);split("MODELS",data.models,left+578);
      stroke(left+524,1110,left+524,1302);
      c.restore();
    } else {
      stroke(left,684,right,684);
      txt(data.demo ? "SAMPLE ENTRY" : data.rank ? "LEADERBOARD" : "PRIVATE ESTIMATE",left,747,25,muted,mono);
      txt(data.rank ? "#"+data.rank : "Unranked",left,841,87,paper,serif,"italic 400");
      txt("THROUGH "+data.through+" UTC",right,822,26,muted,mono,"400","right");
    }
    c.restore();
    stroke(left,h-262,right,h-262);
    txt("Scan to get your",left,h-193,41,paper,sans,"500");
    txt("AI usage report",left-2,h-108,83,lime,serif,"italic 400","left",607);
    txt("rook.build/wrapped",left,h-43,27,paper,mono);
    txt(detail ? "THROUGH "+data.through+" UTC" : data.demo ? "FICTIONAL DATA" : "SELF-REPORTED USAGE",
      left+340,h-44,20,muted,mono);
    // A curved pen stroke leads the eye to the code without entering its quiet zone.
    c.save();
    c.translate(-34,-35);
    c.lineCap="round";
    c.lineJoin="round";
    c.strokeStyle=lime;
    c.lineWidth=4;
    c.beginPath();
    c.moveTo(677,h-152);
    c.bezierCurveTo(765,h-92,840,h-84,896,h-125);
    c.lineTo(867,h-125);
    c.moveTo(896,h-125);
    c.lineTo(886,h-99);
    c.stroke();
    c.restore();
    // Keep the raster aligned at common social preview widths.
    drawQR(c, right - (detail ? 218 : 214), h-230);
    star(right-238,h-201,11,lime);
    star(right+3,h-77,8,paper);
  }
  function download(canvas,year) {
    const a=document.createElement("a");
    a.href=canvas.toDataURL("image/png");
    a.download="builder-wrapped-"+year+".png";
    a.click();
  }
  globalThis.WrappedCard = Object.freeze({paint,download,timeline,board,number,compact,socials,avatarURL,photo});
})();
