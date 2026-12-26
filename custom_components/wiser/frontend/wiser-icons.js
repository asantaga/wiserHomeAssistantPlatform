// Wiser custom icons. Loaded globally so icons work before a card is opened.
(() => {
  const icons = {
    "boost-15": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M7 12H10V22H8V14H7Z M13 12H19V14H15V16H19V22H13V20H17V18H13Z",
      viewBox: "0 0 24 24",
    },
    "boost-30": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M5 12H11V22H5V20H9V18H6V16H9V14H5Z M13 12H19V22H13Z M15 14V20H17V14Z",
      viewBox: "0 0 24 24",
    },
    "boost-45": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M5 12H7V16H9V12H11V22H9V18H5Z M13 12H19V14H15V16H19V22H13V20H17V18H13Z",
      viewBox: "0 0 24 24",
    },
    "boost-1h": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M5 12H9V22H7V14H5Z M13 12H15V16H17V12H19V22H17V18H15V22H13Z",
      viewBox: "0 0 24 24",
    },
    "boost-2h": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M5 12H11V18H7V20H11V22H5V16H9V14H5Z M13 12H15V16H17V12H19V22H17V18H15V22H13Z",
      viewBox: "0 0 24 24",
    },
    "boost-3h": {
      path: "M3 10A10 10 0 0 1 19 4L22 1V9H14L17 6A7 7 0 0 0 6 10Z M5 12H11V22H5V20H9V18H6V16H9V14H5Z M13 12H15V16H17V12H19V22H17V18H15V22H13Z",
      viewBox: "0 0 24 24",
    },
    // W glyph traced from the official Wiser wordmark.
    wiser: {
      path: "M391,155 L399,149 L414,144 L457,143 L478,149 L487,155 L497,167 L524,249 L629,600 L632,604 L744,103 L755,83 L765,72 L780,62 L796,57 L817,57 L834,62 L851,72 L865,86 L711,699 L703,714 L690,727 L678,732 L607,732 L591,727 L577,713 L439,272 L300,713 L286,727 L270,732 L199,732 L183,724 L170,708 L166,699 L12,86 L26,72 L43,62 L60,57 L81,57 L97,62 L112,72 L122,83 L132,101 L154,191 L245,604 L248,600 L375,178 L384,161Z",
      viewBox: "0 0 877 768",
    },
    zigbee: {
      path: "M11.1000 5.0000L11.1000 8.0000A.9 .9 0 0 0 12.9000 8.0000L12.9000 5.0000A.9 .9 0 0 0 11.1000 5.0000Z M5.1364 19.6364L8.1364 16.6364A.9 .9 0 0 0 6.8636 15.3636L3.8636 18.3636A.9 .9 0 0 0 5.1364 19.6364Z M20.1364 18.3636L17.1364 15.3636A.9 .9 0 0 0 15.8636 16.6364L18.8636 19.6364A.9 .9 0 0 0 20.1364 18.3636Z M7.0699 12.6966L12.5699 8.1966A.9 .9 0 0 0 11.4301 6.8034L5.9301 11.3034A.9 .9 0 0 0 7.0699 12.6966Z M11.4301 8.1966L16.9301 12.6966A.9 .9 0 0 0 18.0699 11.3034L12.5699 6.8034A.9 .9 0 0 0 11.4301 8.1966Z M7.1000 11.0000L7.1000 17.0000A.9 .9 0 0 0 8.9000 17.0000L8.9000 11.0000A.9 .9 0 0 0 7.1000 11.0000Z M8.0000 17.9000L16.0000 17.9000A.9 .9 0 0 0 16.0000 16.1000L8.0000 16.1000A.9 .9 0 0 0 8.0000 17.9000Z M16.9000 17.0000L16.9000 11.0000A.9 .9 0 0 0 15.1000 11.0000L15.1000 17.0000A.9 .9 0 0 0 16.9000 17.0000Z M9.75 3.25a2.25 2.25 0 1 0 4.5 0a2.25 2.25 0 1 0-4.5 0Z M1.0 20.25a2.25 2.25 0 1 0 4.5 0a2.25 2.25 0 1 0-4.5 0Z M18.5 20.25a2.25 2.25 0 1 0 4.5 0a2.25 2.25 0 1 0-4.5 0Z",
      viewBox: "0 0 24 24",
    },
  };
  window.customIcons = window.customIcons || {};
  window.customIcons["wiser"] = {
    getIcon: async (name) => icons[name] || {},
    getIconList: async () => [
      ...[15, 30, 45].map(minutes => ({ name: `boost-${minutes}`, keywords: ["opentherm", "hot water", "boost", String(minutes)] })),
      ...[1, 2, 3].map(hours => ({ name: `boost-${hours}h`, keywords: ["heating", "boost", `${hours}h`, "hours"] })),
      { name: "wiser", keywords: ["wiser", "logo", "brand"] },
      { name: "zigbee", keywords: ["wiser", "home", "network"] },
    ],
  };
})();
