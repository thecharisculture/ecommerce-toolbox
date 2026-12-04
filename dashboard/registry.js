// The list of scripts the dashboard shows.
// Each category matches a domain folder under scripts/, and the sidebar groups by it.
// To add a script: add an entry here and create its page under pages/<category>/.

window.TOOLBOX_REGISTRY = [
  {
    category: 'commerce-data',
    label: 'Commerce Data',
    scripts: [
      {
        slug: 'sale-percent-check',
        title: 'Sale Percent Check',
        summary: 'Checks a sale file before it gets pushed to the store.',
        page: 'pages/commerce-data/sale-percent-check.html',
      },
    ],
  },
];
