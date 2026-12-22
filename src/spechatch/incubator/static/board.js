/* SpecHatch Spec Board client bootstrap (full interactive Board & Graph UI in Child Spec 2). */
(function () {
  "use strict";
  const root = document.getElementById("app");
  if (!root) return;
  const heading = document.createElement("h1");
  heading.textContent = "SpecHatch Live Spec Board";
  root.appendChild(heading);
})();
