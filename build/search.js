(function(){
  var q=document.getElementById('q'), box=document.getElementById('results'); if(!q||!box) return;
  var root=(document.querySelector('link[rel=stylesheet]').getAttribute('href')||'').replace('assets/style.css','');
  var idx=null;
  function load(cb){ if(idx) return cb(); fetch(root+'assets/search-index.json').then(function(r){return r.json()}).then(function(d){idx=d;cb();}).catch(function(){box.innerHTML='<p class="muted">Search needs the site to be online.</p>';}); }
  function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
  function run(){ var t=q.value.trim().toLowerCase(); if(t.length<2){box.innerHTML='';return;}
    var words=t.split(/\s+/);
    var hits=idx.map(function(p){ var s=0, T=p.t.toLowerCase(), S=p.s.toLowerCase(), X=p.x.toLowerCase();
      for(var i=0;i<words.length;i++){ var w=words[i]; if(T.indexOf(w)>=0) s+=5; else if(S.indexOf(w)>=0) s+=3; else if(X.indexOf(w)>=0) s+=1; else return null; }
      return {p:p,s:s}; }).filter(Boolean).sort(function(a,b){return b.s-a.s}).slice(0,12);
    box.innerHTML = hits.length ? '<ul class="hits">'+hits.map(function(h){return '<li><a href="'+root+h.p.u+'">'+esc(h.p.t)+'</a> <span class="tag">'+esc(h.p.k)+'</span><br><small>'+esc(h.p.s)+'</small></li>'}).join('')+'</ul>' : '<p class="muted">No matches.</p>';
  }
  q.addEventListener('input',function(){load(run);});
})();
