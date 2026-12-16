// Behavior for the main map page.
(() => {
    "use strict";

    // --- Support dialog -------------------------------------------------
    const supportButton = document.querySelector("#support-button");
    const supportDialog = document.querySelector("#support-dialog");
    const supportCloseButton = document.querySelector("#support-close");

    if (supportButton && supportDialog && supportCloseButton) {
        supportButton.addEventListener("click", () => {
            supportDialog.showModal();
            supportButton.setAttribute("aria-expanded", "true");
        });
        supportCloseButton.addEventListener("click", () => supportDialog.close());
        supportDialog.addEventListener("close", () => {
            supportButton.setAttribute("aria-expanded", "false");
        });
        supportDialog.addEventListener("click", (event) => {
            if (event.target === supportDialog) {
                supportDialog.close();
            }
        });
    }

    const broadcastCollapseButton = document.querySelector("#broadcast-collapse");
    const broadcastCollapseLabel = document.querySelector("#broadcast-collapse-label");
    const broadcastContent = document.querySelector("#broadcast-content");

    if (broadcastCollapseButton && broadcastContent) {
        const setCollapsed = (collapsed) => {
            broadcastContent.hidden = collapsed;
            broadcastCollapseButton.setAttribute("aria-expanded", String(!collapsed));
        };
        setCollapsed(window.matchMedia("(max-width: 760px)").matches);
        broadcastCollapseButton.addEventListener("click", () => setCollapsed(!broadcastContent.hidden));
    }

    // --- Map ------------------------------------------------------------
    const mapElement = document.querySelector("#map");
    const statusElement = document.querySelector("#map-status");
    const listElement = document.querySelector("#vehicle-list");
    const countElement = document.querySelector("#vehicle-count");
    const refreshButton = document.querySelector("#refresh-button");

    if (!mapElement || !statusElement || !listElement || !countElement || !refreshButton) {
        return;
    }

    if (typeof L === "undefined") {
        statusElement.textContent = "Не загрузилась библиотека карты. Проверьте интернет и обновите страницу.";
        statusElement.dataset.state = "error";
        refreshButton.disabled = true;
        return;
    }

    const positionsUrl = mapElement.dataset.positionsUrl;
    const sendUrl = mapElement.dataset.sendUrl;
    const broadcastSender = mapElement.dataset.broadcastSender;
    const visibilityUrl = mapElement.dataset.visibilityUrl;
    const csrfMeta = document.querySelector('meta[name="csrf-token"]');
    const csrfToken = csrfMeta ? csrfMeta.content : "";

    const ulyanovskCenter = [54.3142, 48.4031];
    const liveMarkersById = new Map();
    let latestPositions = [];
    let liveRequestInProgress = false;

    const map = L.map(mapElement, {
        scrollWheelZoom: false,
    }).setView(ulyanovskCenter, 13);
    // Убираем подпись из правого нижнего угла, сохраняя обязательную атрибуцию OSM.
    map.attributionControl.setPosition("bottomleft");

    // Публичный tile.openstreetmap.org может ответить 403 «Access blocked»,
    // если посчитает нагрузку нарушающей tile usage policy. Поэтому пробуем
    // несколько растровых источников по очереди: библиотека Leaflet и вид
    // карты не меняются, подменяется только источник тайлов.
    const TILE_SOURCES = [
        {
            name: "OpenStreetMap Germany (FOSSGIS)",
            url: "https://tile.openstreetmap.de/{z}/{x}/{y}.png",
            attribution:
                '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>',
        },
        {
            name: "OpenStreetMap",
            url: "https://tile.openstreetmap.org/{z}/{x}/{y}.png",
            attribution:
                '&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">OpenStreetMap contributors</a>',
        },
        {
            name: "Esri World Street Map",
            url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
            attribution:
                'Tiles &copy; <a href="https://www.esri.com/" target="_blank" rel="noopener noreferrer">Esri</a>',
        },
    ];

    let tileLayer = null;

    function useTileSource(index) {
        if (index >= TILE_SOURCES.length) {
            console.error("Все источники тайлов недоступны. Проверьте интернет-соединение.");
            return;
        }

        if (tileLayer) {
            map.removeLayer(tileLayer);
        }

        const source = TILE_SOURCES[index];
        let errorCount = 0;
        let switched = false;

        tileLayer = L.tileLayer(source.url, {
            maxZoom: 19,
            attribution: source.attribution,
        });

        tileLayer.on("tileerror", () => {
            if (switched) {
                return;
            }
            errorCount += 1;
            // Единичная ошибка бывает и у рабочего источника. Если не
            // загрузилось несколько тайлов подряд — переключаемся дальше.
            if (errorCount >= 4) {
                switched = true;
                console.warn(`Источник тайлов «${source.name}» недоступен, пробую следующий.`);
                useTileSource(index + 1);
            }
        });

        tileLayer.addTo(map);
    }

    useTileSource(0);

    function setStatus(message, state = "") {
        statusElement.textContent = message;
        if (state) {
            statusElement.dataset.state = state;
        } else {
            delete statusElement.dataset.state;
        }
    }

    function isValidPosition(position) {
        return (
            position &&
            Number.isFinite(Number(position.lat)) &&
            Number.isFinite(Number(position.lon)) &&
            Number(position.lat) >= -90 &&
            Number(position.lat) <= 90 &&
            Number(position.lon) >= -180 &&
            Number(position.lon) <= 180
        );
    }

    function formatTime(isoString) {
        const date = new Date(isoString);
        return Number.isNaN(date.getTime()) ? "неизвестно" : date.toLocaleTimeString("ru-RU");
    }

    function formatAccuracy(accuracy) {
        return accuracy == null ? "" : ` · точность ±${Math.round(Number(accuracy))} м`;
    }

    // --- Icons ----------------------------------------------------------
    function createRouteIcon(routeNumber) {
        // textContent не позволяет значению маршрута превратиться в HTML/скрипт.
        const badge = document.createElement("span");
        badge.className = "bus-marker-badge";
        // На самой метке показываем только номер маршрута.
        badge.textContent = String(routeNumber);

        // Ширина подстраивается под номер, чтобы длинные значения не обрезались.
        const width = Math.min(260, Math.max(56, badge.textContent.length * 9 + 20));

        return L.divIcon({
            className: "bus-marker-icon",
            html: badge,
            iconSize: [width, 36],
            iconAnchor: [width / 2, 18],
        });
    }

    function createLiveIcon(label) {
        // textContent не позволяет подписи передатчика превратиться в HTML/скрипт.
        const badge = document.createElement("span");
        badge.className = "live-marker-badge";
        badge.textContent = label;

        const width = Math.min(260, Math.max(132, label.length * 8 + 24));

        return L.divIcon({
            className: "live-marker-icon",
            html: badge,
            iconSize: [width, 34],
            iconAnchor: [width / 2, 17],
        });
    }

    function createOwnIcon() {
        const dot = document.createElement("span");
        dot.className = "own-marker-dot";
        dot.setAttribute("aria-hidden", "true");

        return L.divIcon({
            className: "own-marker-icon",
            html: dot,
            iconSize: [26, 26],
            iconAnchor: [13, 13],
        });
    }

    function createSharedPassengerIcon() {
        // Пассажир с включённым показом — маленькая оранжевая точка без подписи.
        const dot = document.createElement("span");
        dot.className = "shared-marker-dot";
        dot.setAttribute("aria-hidden", "true");

        return L.divIcon({
            className: "shared-marker-icon",
            html: dot,
            iconSize: [14, 14],
            iconAnchor: [7, 7],
        });
    }

    // --- Popups ---------------------------------------------------------
    function createLivePopup(position) {
        const content = document.createElement("div");
        const title = document.createElement("strong");
        const details = document.createElement("p");

        title.textContent = position.is_own ? `${position.label} (вы)` : position.label;
        details.textContent = `Обновлено: ${formatTime(position.updated_at)}${formatAccuracy(position.accuracy_m)}`;
        content.append(title, details);

        return content;
    }

    function createOwnPopup(position) {
        const content = document.createElement("div");
        const title = document.createElement("strong");
        const details = document.createElement("p");

        title.textContent = position.route_number
            ? `Ваш маршрут № ${position.route_number}`
            : "Ваша геопозиция";
        details.textContent = `Обновлено: ${formatTime(position.updated_at)}${formatAccuracy(position.accuracy_m)}`;
        content.append(title, details);

        return content;
    }

    // --- Side list ------------------------------------------------------
    function renderList() {
        const fragment = document.createDocumentFragment();

        for (const position of latestPositions) {
            const item = document.createElement("li");
            const title = document.createElement("strong");
            const details = document.createElement("span");

            item.className = "vehicle-item vehicle-item--live";
            title.textContent = position.is_own ? `${position.label} (вы)` : position.label;
            details.textContent =
                `Обновлено: ${formatTime(position.updated_at)} · ` +
                `${Number(position.lat).toFixed(4)}, ${Number(position.lon).toFixed(4)}`;
            item.append(title, details);
            fragment.append(item);
        }

        listElement.replaceChildren(fragment);
        countElement.textContent = String(latestPositions.length);
    }

    // --- Markers --------------------------------------------------------
    function renderLiveMarkers(positions) {
        const visibleIds = new Set();

        for (const position of positions) {
            // Своя точка рисуется отдельно, по ответу на отправку координаты.
            if (position.is_own) {
                continue;
            }

            const id = `live-${position.id}`;
            visibleIds.add(id);
            const latlng = [Number(position.lat), Number(position.lon)];
            // Метку с номером маршрута получают только водители. Пассажир,
            // разрешивший показ всем, рисуется маленькой оранжевой точкой,
            // остальные передатчики — подписью с именем.
            const icon = position.is_driver && position.route_number
                ? createRouteIcon(position.route_number)
                : position.is_shared
                    ? createSharedPassengerIcon()
                    : createLiveIcon(position.label);
            let marker = liveMarkersById.get(id);

            if (!marker) {
                marker = L.marker(latlng, {
                    icon,
                    title: position.label,
                    alt: `Точка передатчика: ${position.label}`,
                }).addTo(map);
                liveMarkersById.set(id, marker);
            } else {
                marker.setLatLng(latlng);
                marker.setIcon(icon);
            }

            marker.bindPopup(createLivePopup(position));
        }

        for (const [id, marker] of liveMarkersById) {
            if (!visibleIds.has(id)) {
                marker.remove();
                liveMarkersById.delete(id);
            }
        }
    }

    // --- Loading real positions ----------------------------------------
    async function loadLivePositions() {
        if (!positionsUrl || liveRequestInProgress) {
            return;
        }

        liveRequestInProgress = true;

        try {
            const response = await fetch(positionsUrl, {
                method: "GET",
                headers: { Accept: "application/json" },
                cache: "no-store",
            });

            if (!response.ok) {
                throw new Error(`Сервер ответил HTTP ${response.status}`);
            }

            const payload = await response.json();
            if (payload.mode !== "live" || !Array.isArray(payload.positions)) {
                throw new Error("Ответ сервера не похож на ожидаемый список точек");
            }

            latestPositions = payload.positions.filter(isValidPosition);
            renderLiveMarkers(latestPositions);
            renderList();
            const driverCount = latestPositions.filter((position) => position.is_driver).length;
            setStatus(
                `Активных точек: ${latestPositions.length}, из них водителей: ${driverCount}.`,
                "success",
            );
        } catch (error) {
            console.error("Не удалось получить точки пользователей:", error);
        } finally {
            liveRequestInProgress = false;
        }
    }

    // --- Broadcasting own position -------------------------------------
    const broadcastButton = document.querySelector("#broadcast-toggle");
    const broadcastStatus = document.querySelector("#broadcast-status");
    const BROADCAST_INTERVAL_MS = 5000;
    const GEO_OPTIONS = { enableHighAccuracy: true, timeout: 10000, maximumAge: 2000 };

    let broadcastActive = false;
    let broadcastTimer = null;
    let sendInProgress = false;
    let ownMarker = null;

    function setBroadcastStatus(message, state = "") {
        if (!broadcastStatus) {
            return;
        }
        broadcastStatus.textContent = message;
        if (state) {
            broadcastStatus.dataset.state = state;
        } else {
            delete broadcastStatus.dataset.state;
        }
    }

    function setBroadcastUi(active) {
        if (broadcastCollapseLabel) {
            broadcastCollapseLabel.textContent = active
                ? "Трансляция: включена"
                : "Трансляция: выключена";
        }
        if (!broadcastButton) {
            return;
        }
        broadcastButton.setAttribute("aria-pressed", String(active));
        broadcastButton.textContent = active ? "Остановить трансляцию" : "Начать трансляцию";
        broadcastButton.classList.toggle("broadcast-button--active", active);
    }

    function showOwnPosition(saved) {
        if (!isValidPosition(saved)) {
            return;
        }

        const latlng = [Number(saved.lat), Number(saved.lon)];
        if (!ownMarker) {
            ownMarker = L.marker(latlng, {
                icon: createOwnIcon(),
                title: "Ваша геопозиция",
                alt: "Ваша геопозиция",
                zIndexOffset: 1000,
            }).addTo(map);
        } else {
            ownMarker.setLatLng(latlng);
        }
        ownMarker.bindPopup(createOwnPopup(saved));
    }

    function removeOwnPosition() {
        if (ownMarker) {
            ownMarker.remove();
            ownMarker = null;
        }
    }

    async function sendPosition(geoPosition) {
        if (!broadcastActive || !sendUrl || sendInProgress) {
            return;
        }

        const { latitude, longitude, accuracy } = geoPosition.coords;
        sendInProgress = true;

        try {
            const response = await fetch(sendUrl, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    Accept: "application/json",
                    "X-CSRFToken": csrfToken,
                    ...(broadcastSender ? { "X-ULTrack-Sender": broadcastSender } : {}),
                },
                body: JSON.stringify({ lat: latitude, lon: longitude, accuracy }),
                cache: "no-store",
            });

            if (response.status === 429) {
                // Сервер уже получил свежую точку. Это не ошибка пользователя.
                return;
            }

            if (response.status === 403 || response.status === 409) {
                stopBroadcast({ keepStatus: true });
                setBroadcastStatus(
                    "Сессия изменилась. Обновите страницу перед новой трансляцией.",
                    "error",
                );
                return;
            }

            if (!response.ok) {
                throw new Error(`Сервер ответил HTTP ${response.status}`);
            }

            const saved = await response.json();
            if (!broadcastActive) {
                return;
            }
            showOwnPosition(saved);
            const routeText = saved.route_number
                ? `Маршрут № ${saved.route_number}: `
                : "Передаётся: ";
            setBroadcastStatus(
                `${routeText}${Number(saved.lat).toFixed(4)}, ${Number(saved.lon).toFixed(4)}` +
                    `${formatAccuracy(saved.accuracy_m)} · ${formatTime(saved.updated_at)}`,
                "success",
            );
        } catch (error) {
            console.error("Не удалось передать геопозицию:", error);
            setBroadcastStatus(
                "Не удалось отправить точку на сервер. Проверьте соединение — следующая попытка через 5 секунд.",
                "error",
            );
        } finally {
            sendInProgress = false;
        }
    }

    function handleGeolocationError(error) {
        stopBroadcast({ keepStatus: true });

        if (error && error.code === error.PERMISSION_DENIED) {
            setBroadcastStatus(
                "Доступ к геолокации запрещён. Разрешите его для этого сайта в настройках браузера.",
                "error",
            );
        } else if (error && error.code === error.POSITION_UNAVAILABLE) {
            setBroadcastStatus(
                "Браузер не смог определить местоположение. Включите GPS и попробуйте снова.",
                "error",
            );
        } else {
            setBroadcastStatus(
                "Не удалось получить геопозицию: истекло время ожидания. Попробуйте ещё раз.",
                "error",
            );
        }
    }

    function requestCurrentPosition() {
        if (!broadcastActive || sendInProgress) {
            return;
        }

        navigator.geolocation.getCurrentPosition(sendPosition, handleGeolocationError, GEO_OPTIONS);
    }

    function startBroadcast() {
        if (!("geolocation" in navigator)) {
            setBroadcastStatus("Этот браузер не поддерживает геолокацию.", "error");
            return;
        }
        if (broadcastActive) {
            return;
        }

        broadcastActive = true;
        setBroadcastUi(true);
        setBroadcastStatus("Запрашиваю разрешение на геолокацию…");

        navigator.geolocation.getCurrentPosition(
            (position) => {
                if (!broadcastActive) {
                    return;
                }
                sendPosition(position);
                if (!broadcastTimer) {
                    broadcastTimer = window.setInterval(requestCurrentPosition, BROADCAST_INTERVAL_MS);
                }
            },
            handleGeolocationError,
            GEO_OPTIONS,
        );
    }

    function stopBroadcast({ keepStatus = false } = {}) {
        broadcastActive = false;
        if (broadcastTimer) {
            window.clearInterval(broadcastTimer);
            broadcastTimer = null;
        }
        setBroadcastUi(false);
        removeOwnPosition();

        if (!keepStatus) {
            setBroadcastStatus(
                "Трансляция остановлена. Ваша точка исчезнет с карты в течение 30 секунд.",
            );
        }
    }

    if (broadcastButton) {
        broadcastButton.addEventListener("click", () => {
            if (broadcastActive) {
                stopBroadcast();
            } else {
                startBroadcast();
            }
        });
    }

    // --- Passenger share switch ------------------------------------------
    const shareToggle = document.querySelector("#share-toggle");

    async function saveSharedPosition(shared) {
        const response = await fetch(visibilityUrl, {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                Accept: "application/json",
                "X-CSRFToken": csrfToken,
            },
            body: JSON.stringify({ shared }),
            cache: "no-store",
        });

        if (!response.ok) {
            throw new Error(`Сервер ответил HTTP ${response.status}`);
        }

        return response.json();
    }

    if (shareToggle && visibilityUrl) {
        shareToggle.addEventListener("change", async () => {
            const requested = shareToggle.checked;
            shareToggle.disabled = true;

            try {
                const payload = await saveSharedPosition(requested);
                shareToggle.checked = Boolean(payload.shared);
                // Видимость меняется на сервере: сразу обновляем метки.
                loadLivePositions();
            } catch (error) {
                console.error("Не удалось изменить видимость своей точки:", error);
                shareToggle.checked = !requested;
                setStatus(
                    "Не удалось изменить видимость точки. Проверьте соединение и попробуйте ещё раз.",
                    "error",
                );
            } finally {
                shareToggle.disabled = false;
            }
        });
    }

    // --- Refresh loop ---------------------------------------------------
    function refreshAll() {
        loadLivePositions();
    }

    refreshButton.addEventListener("click", refreshAll);
    refreshAll();

    // MVP по схеме проекта: обычный HTTP-опрос каждые 5 секунд.
    // Позже интервал и транспорт (WebSocket) согласовать отдельно.
    window.setInterval(refreshAll, 5000);
})();
