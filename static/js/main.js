/* Small shared helpers. Map code lives in each map template. */
document.addEventListener("DOMContentLoaded", function () {
  // Enable Bootstrap tooltips where present.
  document.querySelectorAll('[data-bs-toggle="tooltip"]').forEach(function (el) {
    new bootstrap.Tooltip(el);
  });

  // Collapse the mobile navbar after a link click.
  document.querySelectorAll(".navbar-collapse .nav-link").forEach(function (link) {
    link.addEventListener("click", function () {
      var nav = document.querySelector(".navbar-collapse.show");
      if (nav) new bootstrap.Collapse(nav).hide();
    });
  });

  // Fill district options from the selected province on forms that carry data.
  var provinceSelect = document.getElementById("id_province");
  var districtSelect = document.getElementById("id_district");
  var districtDataEl = document.getElementById("district-province-data");
  if (provinceSelect && districtSelect && districtDataEl) {
    var districtMap = JSON.parse(districtDataEl.textContent);
    var filterDistricts = function () {
      var province = provinceSelect.value;
      Array.from(districtSelect.options).forEach(function (opt) {
        if (!opt.value) return;
        var belongs = !province || districtMap[opt.value] === province;
        opt.hidden = !belongs;
        opt.disabled = !belongs;
      });
      if (districtSelect.value && districtSelect.selectedOptions[0] && districtSelect.selectedOptions[0].disabled) {
        districtSelect.value = "";
      }
    };
    provinceSelect.addEventListener("change", filterDistricts);
    filterDistricts();
  }
});
