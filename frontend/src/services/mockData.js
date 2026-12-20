// These fictional records are for interface previews only, not real reports.
export const communities = [
  {
    id: "C001",
    name: "Green Park Community",
    location: "Green Park, Delhi",
    animals: 12,
    shelter: true,
    bedding: "Needs checking",
    priority: "High",
    temperature: 5,
    qrToken: "sample-green-park",
    position: [28.558, 77.206],
  },
  {
    id: "C002",
    name: "Lake View Community",
    location: "Hauz Khas, Delhi",
    animals: 8,
    shelter: false,
    bedding: "Not available",
    priority: "Critical",
    temperature: 4,
    qrToken: "sample-lake-view",
    position: [28.55, 77.2],
  },
  {
    id: "C003",
    name: "Garden Street Community",
    location: "Saket, Delhi",
    animals: 6,
    shelter: true,
    bedding: "Available",
    priority: "Low",
    temperature: 9,
    qrToken: "sample-garden-street",
    position: [28.524, 77.206],
  },
];

export const tasks = [
  {
    id: "T001",
    title: "Provide dry bedding",
    location: "Lake View Community",
    priority: "Critical",
    status: "Open",
    description: "Replace damp bedding and leave a dry weatherproof layer.",
    category: "Bedding",
  },
  {
    id: "T002",
    title: "Inspect animal shelter",
    location: "Green Park Community",
    priority: "High",
    status: "Open",
    description: "Check the shelter entrance, roof, and bedding after rainfall.",
    category: "Shelter check",
  },
];

export const pendingObservations = [
  {
    id: "OBS-DEMO-01",
    community: "Lake View Community",
    submittedBy: "Community feeder",
    submittedAt: "Today · sample",
    shelterCondition: "Shelter missing",
    beddingCondition: "No dry bedding",
    animalsPresent: 8,
    notes: "Sample observation for preview only.",
    photo: "",
  },
];
