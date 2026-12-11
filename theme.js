(function(){
  var root=document.documentElement,btn=document.getElementById("theme");
  function label(){btn.textContent=root.dataset.theme==="dark"?"beige":"dark"}
  label();
  btn.addEventListener("click",function(){
    var next=root.dataset.theme==="dark"?"beige":"dark";
    root.dataset.theme=next;
    try{localStorage.setItem("theme",next)}catch(e){}
    label();
  });
})();
