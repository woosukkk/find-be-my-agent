// 아래 탭 아이콘(외곽선). Astryx 기본 아이콘에 없는 것만 둔다. 색은 currentColor라 탭 상태를 따른다.
const Svg = ({children}) => (
  <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {children}
  </svg>
);

export const ChatIcon = () => (
  <Svg>
    <path d="M4 12a8 8 0 1 1 3.5 6.6L4 20l1.3-3.6A7.9 7.9 0 0 1 4 12Z" />
  </Svg>
);

export const CompassIcon = () => (
  <Svg>
    <circle cx="12" cy="12" r="8.5" />
    <path d="m15.5 8.5-2 5-5 2 2-5 5-2Z" />
  </Svg>
);

export const BoxIcon = () => (
  <Svg>
    <path d="M4 13.5 6.2 6.6A2 2 0 0 1 8.1 5.2h7.8a2 2 0 0 1 1.9 1.4L20 13.5" />
    <path d="M4 13.5V17a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3.5h-4.5l-1 2h-5l-1-2H4Z" />
  </Svg>
);

export const SendIcon = () => (
  <Svg>
    <path d="M12 19V5" />
    <path d="m6 11 6-6 6 6" />
  </Svg>
);

// 카카오 로그인 버튼의 말풍선 기호(가이드: 검은색, 버튼 왼쪽)
export const KakaoIcon = () => (
  <svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true">
    <path fill="currentColor" d="M12 3.5c-5.2 0-9.4 3.3-9.4 7.4 0 2.6 1.7 4.9 4.3 6.2l-1.1 4 4.6-3c.5.1 1.1.1 1.6.1 5.2 0 9.4-3.3 9.4-7.3S17.2 3.5 12 3.5Z" />
  </svg>
);

export const MeIcon = () => (
  <Svg>
    <circle cx="12" cy="8.5" r="3.5" />
    <path d="M5 19.5c1.2-3.3 3.8-5 7-5s5.8 1.7 7 5" />
  </Svg>
);
