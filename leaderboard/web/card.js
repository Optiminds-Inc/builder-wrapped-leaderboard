/* Shared standalone + leaderboard renderer. All drawing and QR generation are offline. */
(() => {
  "use strict";
  const board = "https://rook.build/wrapped/";
  // Static QR for the share card. No visitor or builder identifiers.
  const qrTarget = board + "?utm_source=" + encodeURIComponent("二维码");
  // OpenCV QRCodeEncoder, version 4-L, byte mode. Includes two quiet modules per edge.
  const qr = [
    "0000000000000000000000000000000000000",
    "0000000000000000000000000000000000000",
    "0011111110100001010011011110111111100",
    "0010000010100110001111011000100000100",
    "0010111010110010110100110010101110100",
    "0010111010111011011110000000101110100",
    "0010111010011011101010101110101110100",
    "0010000010111001001011101010100000100",
    "0011111110101010101010101010111111100",
    "0000000000001100110110110110000000000",
    "0011001110001011000111011010010111100",
    "0000011001100001110010101101010010000",
    "0010101010111000011110110110101011000",
    "0010010000110010110110111111001100000",
    "0010111110000100101111111010111101100",
    "0000100101001011010101010101010000000",
    "0011110110001110011100110101110111000",
    "0010001101000100001100110100011100000",
    "0000011111111010100001101000101000100",
    "0011010100011001101010111101010100000",
    "0001101011000000110000100101010011000",
    "0000001001100010110110110100000100000",
    "0011100010011100100110011001101000100",
    "0010011000110010010010101101000100000",
    "0000100011011110011110101111100011000",
    "0000111001100100001110110101110000000",
    "0011010011000010100001111011111101000",
    "0000000000100001001010010010001011000",
    "0011111110000000011110100010101111000",
    "0010000010111010101111010010001000100",
    "0010111010101101100111111011111001100",
    "0010111010011010101000001000101101100",
    "0010111010000111110010010101101011000",
    "0010000010110101010111010011000000000",
    "0011111110110011000111011110011000100",
    "0000000000000000000000000000000000000",
    "0000000000000000000000000000000000000"
  ];
  const qrSide = qr.length + 4;
  const color = { bg: "#0c0d0c", paper: "#f5f2e8", muted: "#aaa99e", line: "#383a34", lime: "#d2fa91" };
  const {bg, paper, muted, line, lime} = color;
  const mint = "#65d6b2";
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
    const activeOnly = new Set((data.activeOnly || []).filter(day => !(day in data.days)));
    const days = [...Object.keys(data.days), ...activeOnly].sort();
    const months = Array(12).fill(0);
    const monthDays = Array(12).fill(0), missingDays = Array(12).fill(0);
    const milestones = [];
    let target = 1000;
    let cumulative = 0, half = null, peak = null, streak = 0, longest = 0, previous = 0;
    for (const day of days) {
      const ms = Date.parse(day);
      streak = ms - previous === 86400000 ? streak + 1 : 1;
      previous = ms;
      longest = Math.max(streak, longest);
      // Evidence of activity can extend a streak but cannot supply a token count.
      const month = +day.slice(5,7)-1;
      monthDays[month]++;
      if (activeOnly.has(day)) {
        missingDays[month]++;
        continue;
      }
      if (!peak || data.days[day] > data.days[peak]) peak = day;
      months[month] += data.days[day];
      cumulative += data.days[day];
      if (!half && cumulative >= data.tokens/2) half = day;
      while (cumulative >= target) {
        milestones.push([day, target]);
        target *= 10;
      }
    }
    return {days, activeOnly, peak, half, longest, months, monthDays, missingDays, milestones};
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

  // Paint only the light modules. The gaps and the four-module quiet zone
  // inherit the dark card underneath or stay transparent on a PNG canvas.
  function drawQR(c, x, y, unit = 5) {
    const end = qr.length - 9;
    const finders = [[2, 2], [end, 2], [2, end]];
    c.save();
    c.translate(x, y);
    c.scale(unit, unit);
    const ink = c.createLinearGradient(4, 4, qrSide - 4, qrSide - 4);
    ink.addColorStop(0, "#e5ffae");
    ink.addColorStop(.48, lime);
    ink.addColorStop(1, "#a1f7b7");
    c.fillStyle = c.strokeStyle = ink;
    c.lineCap = c.lineJoin = "round";
    c.lineWidth = .94;

    // Join neighboring modules into short, soft-ended strokes.
    qr.forEach((row, j) => [...row].forEach((bit, i) => {
      if (bit !== "1" || finders.some(([a, b]) => i >= a && i < a + 7 && j >= b && j < b + 7)) return;
      const px = i + 2.5, py = j + 2.5;
      c.beginPath();
      c.arc(px, py, .49, 0, Math.PI * 2);
      c.fill();
      c.beginPath();
      if (row[i + 1] === "1") { c.moveTo(px, py); c.lineTo(px + 1, py); }
      if (qr[j + 1]?.[i] === "1") { c.moveTo(px, py); c.lineTo(px, py + 1); }
      c.stroke();
    }));

    c.lineWidth = 1;
    for (const [i, j] of finders) {
      c.beginPath();
      c.roundRect(i + 2.5, j + 2.5, 6, 6, .4);
      c.stroke();
      c.beginPath();
      c.arc(i + 5.5, j + 5.5, 1.52, 0, Math.PI * 2);
      c.fill();
    }
    c.restore();
  }

  function paint(canvas, data, mode = "calendar", avatar = null) {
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
    txt(data.year+"    /    CODING TOKENS",right,90,25,muted,mono,"400","right");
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
      const base=858, height=mode==="month"?160:186, max=Math.max(...t.months);
      const peakIndex=max ? t.months.indexOf(max) : -1;
      const names="JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split(" ");
      const monthly=mode==="month";
      const cutoffMonth=+data.through.slice(5,7)-1;
      if (monthly) {
        txt("d = active days",left,649,22,muted,mono);
        if (t.activeOnly.size) txt("• Missing token counts on some days",right,649,22,mint,mono,"400","right");
      }
      for (let i=0;i<12;i++) {
        const x=left+width*(i+.5)/12;
        if (!monthly) {
          txt(names[i],x,902,22,muted,mono,"400","center");
          continue;
        }
        const future=i>cutoffMonth, peak=i===peakIndex;
        txt(names[i],x,890,22,future?"#686960":peak?lime:muted,mono,"400","center");
        if (future) continue;
        const count=t.monthDays[i], missing=t.missingDays[i]>0;
        txt(count ? count+"d" : "—",x,922,24,missing?mint:count?paper:muted,mono,"400","center");
        if (missing) txt("•",x+31,922,24,mint,mono,"400","center");
        const n=t.months[i];
        if (n) {
          const dy=Math.max(2,height*n/max);
          c.fillStyle=peak?lime:paper;
          c.fillRect(x-31,base-dy,62,dy);
          txt(compact(n),x,base-dy-14,20,peak?lime:paper,mono,"400","center",85);
        } else if (count) {
          // No bar and no numeric zero when only an activity date survived.
          txt("N/A",x,base-14,20,mint,mono,"400","center");
        }
      }
      if (t.activeOnly.size && (mode==="calendar" || mode==="day")) {
        const y=mode==="calendar" ? 674 : 658;
        c.fillStyle=mint;
        c.fillRect(423,y-17,18,18);
        txt("Active · tokens unknown",452,y,21,mint,mono);
      }
      if(mode==="day") {
        const start=Date.UTC(data.year,0,1), end=Date.UTC(data.year+1,0,1);
        const step=width*86400000/(end-start);
        for(const day of t.days) {
          const x=left+width*(Date.parse(day)-start)/(end-start);
          if (t.activeOnly.has(day)) {
            c.fillStyle=mint;
            c.beginPath();
            c.arc(x+step/2,base-3,step*.44,0,2*Math.PI);
            c.fill();
            continue;
          }
          const dy=height*data.days[day]/data.days[t.peak];
          c.fillStyle=day===t.peak?lime:paper;
          c.fillRect(x,base-Math.max(dy,1),day===t.peak?4:step*.8,Math.max(dy,1));
        }
        if (t.peak) txt(showDate(t.peak)+"   "+compact(data.days[t.peak]),left,658,23,lime,mono);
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
          c.fillStyle=t.activeOnly.has(iso) ? mint : shades[index];
          c.fillRect(x,y,step-3,step-3);
          if(iso===t.peak) {
            c.strokeStyle=paper; c.lineWidth=3;
            c.strokeRect(x-1,y-1,step-1,step-1);
          }
        }
      }
      stroke(left,base+1,right,base+1,"#6e7066");
      c.save(); c.translate(0,-23);
      const points = [
        ["FIRST ACTIVE",t.days.length ? showDate(t.days[0]) : "—"],
        ["HALFWAY",t.half ? showDate(t.half) : "—"],
        ["PEAK DAY",t.peak ? showDate(t.peak)+"  ·  "+compact(data.days[t.peak]) : "—"]
      ];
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
      txt(data.rank ? "LEADERBOARD" : "PRIVATE ESTIMATE",left,747,25,muted,mono);
      txt(data.rank ? "#"+data.rank : "Unranked",left,841,87,paper,serif,"italic 400");
      txt("THROUGH "+data.through+" UTC",right,822,26,muted,mono,"400","right");
    }
    c.restore();
    stroke(left,h-262,right,h-262);
    txt("Scan to get your",left,h-193,41,paper,sans,"500");
    txt("AI usage report for "+data.year,left-2,h-108,74,lime,serif,"italic 400","left",765);
    txt("rook.build/wrapped",left,h-43,27,paper,mono);
    txt(detail ? "THROUGH "+data.through+" UTC" : "SELF-REPORTED USAGE",
      left+340,h-44,20,muted,mono);
    // Arc above the dated title and stop before the QR's quiet zone.
    c.save();
    c.lineCap="round";
    c.lineJoin="round";
    c.strokeStyle=lime;
    c.lineWidth=4;
    c.beginPath();
    c.moveTo(442,h-204);
    c.bezierCurveTo(566,h-244,765,h-233,860,h-168);
    c.lineTo(829,h-169);
    c.moveTo(860,h-168);
    c.lineTo(847,h-197);
    c.stroke();
    c.restore();
    // Keep the raster aligned at common social preview widths.
    drawQR(c, right - 220, h-234);
    star(right-238,h-201,11,lime);
    star(right+3,h-77,8,lime);
  }
  function download(canvas,year) {
    const a=document.createElement("a");
    a.href=canvas.toDataURL("image/png");
    a.download="builder-wrapped-"+year+".png";
    a.click();
  }
  globalThis.WrappedCard = Object.freeze({paint,drawQR,qrTarget,qrSide,download,timeline,board,number,compact,socials,avatarURL,photo});
})();
