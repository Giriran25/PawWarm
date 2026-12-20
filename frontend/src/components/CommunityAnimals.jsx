export default function CommunityAnimals({ className = "" }) {
  return (
    <svg
      className={`community-animals ${className}`}
      viewBox="0 0 760 520"
      role="img"
      aria-label="Illustration of community dogs beside a warm winter shelter"
      focusable="false"
    >
      <rect width="760" height="520" fill="#dbe7df" />
      <circle cx="570" cy="104" r="52" fill="#f0d7a7" opacity=".92" />
      <circle cx="570" cy="104" r="76" fill="#f0d7a7" opacity=".14" />
      <path d="M0 295 118 188l91 91 122-150 132 158 89-92 208 150v175H0Z" fill="#a9beb0" />
      <path d="m0 328 167-83 111 71 131-91 107 92 116-53 128 73v183H0Z" fill="#c6d6c9" />
      <path d="M0 376q150-36 290 0t470 0v144H0Z" fill="#f2f2e9" />
      <path d="M0 427q192-42 363-4t397-8v105H0Z" fill="#e7ece3" />
      <g className="community-shelter">
        <path d="m318 286 113-90 124 90Z" fill="#6c5948" />
        <path d="m306 287 126-102 136 102-8 12-127-93-119 93Z" fill="#efe9d8" />
        <rect x="334" y="286" width="207" height="118" rx="5" fill="#b68e64" />
        <rect x="423" y="321" width="57" height="83" rx="28" fill="#3b4338" />
        <rect x="362" y="313" width="34" height="33" rx="5" fill="#f4d293" />
        <path d="M359 309h40v40h-40z" fill="none" stroke="#745d42" strokeWidth="7" />
        <path d="M334 405h207v14H334z" fill="#765e47" />
        <path d="M415 412q35-27 80 0" fill="#d2b88e" />
      </g>
      <g className="community-tree" fill="#456653">
        <path d="m100 350 57-132 57 132h-35l37 56H98l37-56Z" />
        <path d="m620 359 47-111 48 111h-31l34 49h-103l33-49Z" />
      </g>
      <g className="community-dog dog-one">
        <ellipse cx="252" cy="386" rx="58" ry="28" fill="#855f42" />
        <path d="M286 374q20-35 42-16l13 27-22 20-34-4Z" fill="#855f42" />
        <ellipse cx="331" cy="372" rx="24" ry="22" fill="#a67952" />
        <path d="m319 354-10-25 23 14m16 13 12-22 5 31" fill="#855f42" />
        <path d="M213 399v37m27-30v30m52-34v34m24-33v33" stroke="#614b38" strokeWidth="11" strokeLinecap="round" />
        <path d="M198 376q-25-24-36 3" fill="none" stroke="#855f42" strokeWidth="9" strokeLinecap="round" />
        <circle cx="338" cy="368" r="3" fill="#282d29" />
        <path d="M349 380q9 2 14-3" fill="none" stroke="#342e29" strokeWidth="3" strokeLinecap="round" />
      </g>
      <g className="community-dog dog-two">
        <ellipse cx="526" cy="402" rx="43" ry="22" fill="#d8c8a9" />
        <path d="M548 394q13-31 31-19l12 24-19 18-25-4Z" fill="#d8c8a9" />
        <ellipse cx="585" cy="389" rx="19" ry="18" fill="#d8c8a9" />
        <path d="m575 375-7-21 20 12m12 12 13-15 1 25" fill="#a98a65" />
        <path d="M497 414v27m21-25v25m41-29v29m20-29v29" stroke="#8f7759" strokeWidth="8" strokeLinecap="round" />
        <circle cx="590" cy="386" r="2.5" fill="#282d29" />
        <path d="M599 397q7 2 11-2" fill="none" stroke="#584c3e" strokeWidth="2.5" strokeLinecap="round" />
      </g>
      <g className="community-dog dog-three">
        <ellipse cx="414" cy="430" rx="29" ry="16" fill="#f0e2c7" />
        <circle cx="441" cy="419" r="15" fill="#f0e2c7" />
        <path d="m433 408-6-16 17 10m8 7 11-12 1 19" fill="#bd9b73" />
        <path d="M394 438v19m18-18v18m27-20v20m15-19v19" stroke="#ad8e6d" strokeWidth="6" strokeLinecap="round" />
        <circle cx="445" cy="417" r="2" fill="#282d29" />
      </g>
      <path d="M0 456q145-18 280 0t250-2 230 0v66H0Z" fill="#fffdf5" opacity=".8" />
      <g className="community-snow" fill="#fffdf6">
        <circle cx="121" cy="109" r="3" /><circle cx="233" cy="155" r="2" />
        <circle cx="430" cy="105" r="3" /><circle cx="679" cy="191" r="2.5" />
        <circle cx="78" cy="240" r="2" /><circle cx="516" cy="226" r="2" />
      </g>
    </svg>
  );
}
