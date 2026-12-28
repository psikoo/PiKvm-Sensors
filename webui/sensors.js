(() => {
  // Prevent from injecting the script multiple times, just in case
  if (window.__arduinoSensorsLoaded) return;
  window.__arduinoSensorsLoaded = true;
  // Select the back button on the left of the navbar
  const navbar = document.getElementById("navbar");
  if (!navbar) return;
  const backButton = navbar.querySelector("li.left");
  if (!backButton) return;
  // Create sensorDropdown
  const sensorDropdown = document.createElement("li");
  sensorDropdown.className = "left";
  sensorDropdown.id = "sensor-dropdown";
  sensorDropdown.innerHTML = `
    <div class="menu-item menu-button" href="#">
      <img class="led-gray" src="../share/svg/led-beacon.svg">
      <span>Sensors</span>
    </div>
    <div class="hidden menu" id="sensor-menu" tabindex="-1" style="">
      <div class="text" id="sensor-status-row" style="padding-bottom: 6px;">
        <b id="sensor-status">Loading...</b>
      </div>
      <hr>
      <table class="kv">
        <tbody id="sensor-kv-body"></tbody>
      </table>
    </div>
  `;
  // Add sensorDropdown after the back button
  navbar.insertBefore(sensorDropdown, backButton.nextSibling);
  // Create selectors for the menu
  const button = sensorDropdown.querySelector(".menu-button");
  const menu = sensorDropdown.querySelector(".menu");
  const status = sensorDropdown.querySelector("#sensor-status");
  const kvBody = sensorDropdown.querySelector("#sensor-kv-body");

  function positionMenu() {
    const rect = button.getBoundingClientRect();
    const menuWidth = menu.offsetWidth || 240;
    const left = Math.max(8, Math.min(rect.left, window.innerWidth - menuWidth - 8));
    menu.style.left = `${Math.round(left)}px`;
    menu.style.right = "auto";
  }

  function setMenuOpen(open) {
    menu.classList.toggle("hidden", !open);
    button.classList.toggle("menu-button-pressed", open);
    button.classList.remove("menu-button-open");

    if (open) {
      positionMenu();
    } else {
      menu.style.left = "";
      menu.style.right = "";
    }
  }

  // Stop host navbar pointer/mouse handlers from interfering with the toggle
  ["pointerdown", "mousedown"].forEach((evt) => {
    button.addEventListener(evt, (e) => {
      e.stopPropagation();
    });
  });
  button.addEventListener("click", (e) => {
    e.preventDefault();
    e.stopPropagation();
    // Close other navbar menus using PiKVM's pressed class
    document.querySelectorAll("#navbar .menu:not(.hidden)").forEach((m) => {
      if (m !== menu) {
        m.classList.add("hidden");
        m.style.left = "";
        m.style.right = "";
      }
    });
    document.querySelectorAll("#navbar .menu-button-pressed").forEach((b) => {
      if (b !== button) b.classList.remove("menu-button-pressed");
    });
    // Close if open, open if closed
    setMenuOpen(menu.classList.contains("hidden"));
  });
  // Close menu if pressed/clicked outside the dropdown
  document.addEventListener("pointerdown", (e) => {
    const path = e.composedPath ? e.composedPath() : [];
    const inside = path.includes(sensorDropdown) || sensorDropdown.contains(e.target);
    if (!inside) setMenuOpen(false);
  });
  // Close menu on escape
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") setMenuOpen(false);
  });
  // Keep left-side dropdown aligned on resize while open
  window.addEventListener("resize", () => {
    if (!menu.classList.contains("hidden")) positionMenu();
  });

  // Custom formatting table
  // Must have label, can either have formatter or unit
  const FORMATS = {
    temperature: { label: "Temperature", unit: "°C" },
    humidity: { label: "Humidity", unit: "%" },
    potentiometer: { label: "Potentiometer" },
    ms: { label: "Uptime", formatter: formatUptime },
    acceleration: { label: "Acceleration", formatter: formatAccel },
  };

  function formatAccel(accel) {
    return `${accel.x.toFixed(3)}, ${accel.y.toFixed(3)}, ${accel.z.toFixed(3)} g`;
  }
  function formatUptime(ms) {
    const s = Math.floor(ms / 1000);
    const m = Math.floor(s / 60);
    const h = Math.floor(m / 60);
    return `${h}h ${m % 60}m ${s % 60}s`;
  }

  function humanizeKey(key) {
    return String(key)
      .replace(/[_-]+/g, " ") // Change _ and - to space
      .replace(/([a-z])([A-Z])/g, "$1 $2") // Space cammelCase words
      .replace(/\b\w/g, (c) => c.toUpperCase()); // Capitalize first leter
  }

  function formatValue(key, value) {
    const format = FORMATS[key];
    if(format) {
      if (format.formater) {
        return format.formater(value);
      }
      if (format.unit) {
        return `${value} ${format.unit}`;
      }
    }
    if (value !== null && typeof value === "object") {
      if (Array.isArray(value)) return value.join(", ");
      return Object.entries(value).map(([k, v]) => `${k}: ${typeof v === "number" ? v.toFixed(3) : v}`).join(", ");
    }
    return String(value);
  }

  function renderRows(data) {
    const rows = Object.entries(data).map(([key, value]) => {
      const tr = document.createElement("tr");

      const tdLabel = document.createElement("td");
      tdLabel.textContent = FORMATS[key] ? FORMATS[key].label : humanizeKey(key);

      const tdValue = document.createElement("td");
      tdValue.className = "value";
      tdValue.textContent = formatValue(key, value);

      tr.append(tdLabel, tdValue);
      return tr;
    });

    kvBody.replaceChildren(...rows);
  }

  // Fetch data from local API
  async function poll() {
    try {
      const res = await fetch("/api/custom/sensors", { cache: "no-store", credentials: "same-origin" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const { age_s, data } = await res.json();
      if (!data || typeof data !== "object") throw new Error("no data");

      status.textContent = `${age_s > 15 ? "STALE" : "LIVE"} (${age_s.toFixed(2)}s)`;
      renderRows(data);
    } catch (err) { status.textContent = `OFFLINE: ${err.message}`; }
  }

  poll();
  setInterval(poll, 2000);
})();