(function () {
  "use strict";

  var reducirMovimiento = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Menú en pantallas pequeñas
  var botonMenu = document.getElementById("botonMenu");
  if (botonMenu) {
    botonMenu.addEventListener("click", function () {
      var lateral = document.getElementById("lateral");
      var abierto = lateral.classList.toggle("abierto");
      botonMenu.setAttribute("aria-expanded", abierto ? "true" : "false");
    });
  }

  // Filas de soportes: agregar y quitar
  document.addEventListener("click", function (evento) {
    var agregar = evento.target.closest("[data-agregar-fila]");
    if (agregar) {
      var lista = document.getElementById(agregar.getAttribute("data-agregar-fila"));
      var nueva = lista.querySelector(".fila-soporte").cloneNode(true);
      nueva.querySelector("input[type=file]").value = "";
      lista.appendChild(nueva);
      nueva.querySelector("select").focus();
      return;
    }
    var quitar = evento.target.closest("[data-quitar-fila]");
    if (quitar) {
      var fila = quitar.closest(".fila-soporte");
      if (fila.parentElement.querySelectorAll(".fila-soporte").length > 1) {
        fila.remove();
      } else {
        fila.querySelector("input[type=file]").value = "";
      }
    }
  });

  // Confirmación de acciones que no se pueden deshacer
  document.addEventListener("submit", function (evento) {
    var mensaje = evento.target.getAttribute("data-confirmar");
    if (mensaje && !window.confirm(mensaje)) {
      evento.preventDefault();
    }
  });

  // Cifras que cuentan desde cero
  function formatear(valor, formato) {
    var texto = Math.round(valor).toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return formato === "pesos" ? "$" + texto : texto;
  }
  document.querySelectorAll("[data-contar]").forEach(function (elemento) {
    var final = Number(elemento.getAttribute("data-contar")) || 0;
    var formato = elemento.getAttribute("data-formato");
    if (reducirMovimiento || final === 0) { return; }
    var inicio = null;
    var duracion = 900;
    function paso(tiempo) {
      if (!inicio) { inicio = tiempo; }
      var avance = Math.min((tiempo - inicio) / duracion, 1);
      var suave = 1 - Math.pow(1 - avance, 3);
      elemento.textContent = formatear(final * suave, formato);
      if (avance < 1) { window.requestAnimationFrame(paso); }
    }
    elemento.textContent = formatear(0, formato);
    window.requestAnimationFrame(paso);
  });

  // Menú de ayudas
  var panel = document.getElementById("panelAyudas");
  if (!panel) { return; }
  var boton = document.getElementById("botonAyudas");
  var velo = document.getElementById("veloAyudas");
  var buscar = document.getElementById("buscarAyudas");
  var sugeridas = document.getElementById("ayudasSugeridas");
  var sinResultados = document.getElementById("ayudasSinResultados");
  var preguntas = Array.prototype.slice.call(panel.querySelectorAll(".pregunta"));
  var contexto = panel.getAttribute("data-contexto");

  // Las preguntas de la pantalla actual se muestran primero
  preguntas.forEach(function (pregunta) {
    var etiquetas = (pregunta.getAttribute("data-etiquetas") || "").split(" ");
    if (etiquetas.indexOf(contexto) !== -1 && sugeridas.querySelectorAll(".pregunta").length < 5) {
      sugeridas.appendChild(pregunta);
    }
  });
  sugeridas.hidden = sugeridas.querySelectorAll(".pregunta").length === 0;
  panel.querySelectorAll("[data-categoria]").forEach(function (seccion) {
    if (!seccion.querySelector(".pregunta")) { seccion.hidden = true; }
  });

  function abrir() {
    velo.hidden = false;
    panel.hidden = false;
    // Doble cuadro para que la transición se vea al aparecer
    window.requestAnimationFrame(function () {
      window.requestAnimationFrame(function () { document.body.classList.add("ayudas-abierto"); });
    });
    boton.setAttribute("aria-expanded", "true");
    window.setTimeout(function () { buscar.focus(); }, 150);
  }
  function cerrar() {
    document.body.classList.remove("ayudas-abierto");
    boton.setAttribute("aria-expanded", "false");
    window.setTimeout(function () { panel.hidden = true; velo.hidden = true; }, reducirMovimiento ? 0 : 350);
    boton.focus();
  }
  boton.addEventListener("click", abrir);
  velo.addEventListener("click", cerrar);
  document.getElementById("cerrarAyudas").addEventListener("click", cerrar);
  document.addEventListener("keydown", function (evento) {
    if (evento.key === "Escape" && document.body.classList.contains("ayudas-abierto")) { cerrar(); }
  });

  function normalizar(texto) {
    return texto.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "");
  }
  buscar.addEventListener("input", function () {
    var consulta = normalizar(buscar.value.trim());
    var visibles = 0;
    preguntas.forEach(function (pregunta) {
      var coincide = !consulta || normalizar(pregunta.textContent).indexOf(consulta) !== -1;
      pregunta.hidden = !coincide;
      if (coincide) { visibles += 1; }
      if (consulta && coincide && consulta.length > 2) { pregunta.open = true; }
      if (!consulta) { pregunta.open = false; }
    });
    panel.querySelectorAll(".ayudas-seccion").forEach(function (seccion) {
      var conPreguntas = seccion.querySelectorAll(".pregunta:not([hidden])").length > 0;
      seccion.style.display = conPreguntas ? "" : "none";
    });
    sinResultados.style.display = visibles ? "none" : "block";
  });
})();
