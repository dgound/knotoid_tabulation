document.querySelectorAll('[data-tex]').forEach(node=>{node.textContent=node.dataset.tex;KnotoidMath.render(node,node.dataset.tex,node.dataset.tex)});
