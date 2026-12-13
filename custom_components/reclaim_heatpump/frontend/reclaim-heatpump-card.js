/*
 * Reclaim heat pump card.
 *
 * Served and loaded by the reclaim_heatpump integration, so it appears in the
 * dashboard "Add card" list as "Reclaim heat pump". It finds the heat pump's
 * entities by itself and lays out cards that ship with Home Assistant:
 *
 *   - tank temperature and power now, and energy used today
 *   - power and tank temperature over the last 24 hours
 *   - a date picker for earlier data, with temperature and energy graphs and an energy total that follow the picked range
 */

const CARD_TYPE = "reclaim-heatpump-card";
const PLATFORM = "reclaim_heatpump";
const KEYS = {
  tank_entity: "tank_temperature",
  power_entity: "power",
  energy_entity: "energy",
};
// What each sensor must measure. An entity that measures something else is
// never used, even if it was picked in the editor.
const DEVICE_CLASS = {
  tank_entity: "temperature",
  power_entity: "power",
  energy_entity: "energy",
};

function deviceClass(hass, entityId) {
  return hass?.states?.[entityId]?.attributes?.device_class;
}

function heatPumpSensors(hass, deviceId) {
  return Object.values(hass?.entities ?? {}).filter(
    (entry) =>
      entry.platform === PLATFORM &&
      entry.entity_id.startsWith("sensor.") &&
      (!deviceId || entry.device_id === deviceId),
  );
}

function findEntity(hass, option, deviceId) {
  const key = KEYS[option];
  const wanted = DEVICE_CLASS[option];
  const sensors = heatPumpSensors(hass, deviceId).filter(
    (entry) => deviceClass(hass, entry.entity_id) === wanted,
  );
  const match =
    sensors.find((entry) => entry.translation_key === key) ??
    sensors.find((entry) => entry.entity_id.endsWith(`_${key}`)) ??
    // The tank is the only temperature sensor turned on by default besides
    // ambient, so as a last resort skip ambient and take the first other one.
    sensors.find(
      (entry) =>
        option !== "tank_entity" || !entry.entity_id.includes("ambient"),
    );
  return match?.entity_id;
}

function resolveEntities(hass, config) {
  const resolved = {};
  for (const option of Object.keys(KEYS)) {
    const picked = config[option];
    resolved[option] =
      picked && deviceClass(hass, picked) === DEVICE_CLASS[option]
        ? picked
        : findEntity(hass, option, config.device_id);
  }
  return resolved;
}

function buildCards(config, entities) {
  const { tank_entity: tank, power_entity: power, energy_entity: energy } =
    entities;
  const key = `energy_reclaim_${(config.device_id || "default").slice(-8)}`;
  const hours = Number(config.hours_to_show) || 24;
  return {
    type: "vertical-stack",
    cards: [
      {
        // Today on the left, the recent graph on the right.
        type: "horizontal-stack",
        cards: [
          {
            type: "vertical-stack",
            cards: [
              {
                type: "glance",
                title: config.title ?? "Today",
                columns: 2,
                entities: [
                  { entity: tank, name: "Tank" },
                  { entity: power, name: "Power" },
                ],
              },
              {
                type: "statistic",
                name: "Energy used today",
                entity: energy,
                stat_type: "change",
                period: { calendar: { period: "day" } },
              },
            ],
          },
          {
            type: "history-graph",
            title: `Last ${hours} hours`,
            hours_to_show: hours,
            entities: [
              { entity: power, name: "Power" },
              { entity: tank, name: "Tank temperature" },
            ],
          },
        ],
      },
      { type: "energy-date-selection", collection_key: key },
      {
        type: "statistics-graph",
        title: "Tank temperature",
        energy_date_selection: true,
        collection_key: key,
        chart_type: "line",
        stat_types: ["mean", "min", "max"],
        entities: [{ entity: tank, name: "Tank" }],
      },
      {
        type: "statistics-graph",
        title: "Energy used",
        energy_date_selection: true,
        collection_key: key,
        chart_type: "bar",
        stat_types: ["change"],
        entities: [{ entity: energy, name: "Energy" }],
      },
      {
        type: "statistic",
        name: "Energy used in selected range",
        entity: energy,
        stat_type: "change",
        collection_key: key,
        period: { energy_date_selection: {} },
      },
    ],
  };
}

class ReclaimHeatpumpCard extends HTMLElement {
  static getStubConfig(hass) {
    const device = heatPumpSensors(hass).find((entry) => entry.device_id);
    return device ? { device_id: device.device_id } : {};
  }

  static getConfigForm() {
    const entity = (key) => ({
      name: key,
      selector: {
        entity: { filter: { integration: PLATFORM, domain: "sensor" } },
      },
    });
    return {
      schema: [
        { name: "title", selector: { text: {} } },
        {
          name: "device_id",
          selector: { device: { filter: { integration: PLATFORM } } },
        },
        {
          name: "hours_to_show",
          selector: { number: { min: 1, max: 168, mode: "box" } },
        },
        {
          type: "expandable",
          name: "",
          title: "Entities (found automatically)",
          schema: Object.keys(KEYS).map(entity),
        },
      ],
      computeLabel: (schema) =>
        ({
          title: "Title",
          device_id: "Heat pump",
          hours_to_show: "Hours in the recent graph",
          tank_entity: "Tank temperature",
          power_entity: "Power",
          energy_entity: "Energy",
        })[schema.name],
    };
  }

  setConfig(config) {
    this._config = { ...config };
    this._signature = undefined;
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 14;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  async _render() {
    if (!this._config || !this._hass) return;
    const entities = resolveEntities(this._hass, this._config);
    const missing = Object.entries(entities)
      .filter(([, value]) => !value)
      .map(([option]) => option);
    const cardConfig = missing.length
      ? {
          type: "markdown",
          content:
            "**Reclaim heat pump:** couldn't find these sensors: " +
            missing.map((option) => KEYS[option].replace("_", " ")).join(", ") +
            ". Check the Reclaim heat pump integration is set up, or " +
            "pick the entities in the card editor.",
        }
      : buildCards(this._config, entities);

    const signature = JSON.stringify(cardConfig);
    if (signature === this._signature) {
      if (this._card) this._card.hass = this._hass;
      return;
    }
    this._signature = signature;

    const helpers = await window.loadCardHelpers();
    if (signature !== this._signature) return; // a newer render started
    const card = helpers.createCardElement(cardConfig);
    card.hass = this._hass;
    this._card = card;
    this.replaceChildren(card);
  }
}

if (!customElements.get(CARD_TYPE)) {
  customElements.define(CARD_TYPE, ReclaimHeatpumpCard);
  window.customCards = window.customCards || [];
  window.customCards.push({
    type: CARD_TYPE,
    name: "Reclaim heat pump",
    description:
      "Tank temperature, power and energy: now, the last 24 hours, and any earlier date.",
    preview: true,
    documentationURL: "https://github.com/tastyfrankfurt/reclaim-ha-v2#dashboard-card",
  });
}
