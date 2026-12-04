import {useState} from 'react';
import {Button} from '@astryxdesign/core/Button';
import {CheckboxInput} from '@astryxdesign/core/CheckboxInput';
import {Dialog} from '@astryxdesign/core/Dialog';
import {HStack} from '@astryxdesign/core/HStack';
import {Text} from '@astryxdesign/core/Text';
import {VStack} from '@astryxdesign/core/VStack';
import {Slime} from './Slime.jsx';

// 처음 쓸 때 뜨는 사용법(4장). '다시 보지 않기'를 체크하고 닫으면 이 기기에서는 다시 안 뜬다. 나 탭에서 다시 볼 수 있다.
const KEY = 'find.guide.done';

/** 페이지마다 피니가 그 내용에 맞는 동작을 한다(캐릭터는 이 하나뿐). */
const PAGES = [
  {mood: 'idle', title: '반가워요, 피니예요', text: '말로 알려 주면 나를 알아가요. 나이·상태·바쁜 기간처럼 지원 조건에 필요한 것만, 이 기기에만 저장해요.'},
  {mood: 'think', title: '관심 분야를 정해요', text: "'영화 쪽도 챙겨 줘'처럼 말하면 무엇을, 왜 찾는지 물어보고 데스크에 탭을 만들어요. 그다음부터는 매일 알아서 찾고, 아침 8시 30분에 새로 찾은 걸 대화로 정리해 드려요(시간은 말로 바꿀 수 있어요)."},
  {mood: 'work', title: '판정은 데스크에서', text: '찾은 공고마다 가능·확인 필요·불가와 그 근거, 일정 겹침을 보여 줘요. 진행·나중에·빼기로 정해요.'},
  {mood: 'happy', title: '진행하면 끝까지', text: "진행한 일은 메뉴의 '진행 중인 일'에서 체크리스트와 아이디어로 마감까지 챙겨요. 빈 곳을 두 번 누르면 피니가 달려와요."},
];

/** 이 기기에서 아직 '다시 보지 않기'를 안 했으면 true. */
export function guideDue() {
  try {
    return localStorage.getItem(KEY) !== '1';
  } catch {
    return false; // 저장소를 못 쓰면 매번 뜨지 않게
  }
}

export default function Guide({isOpen, onClose}) {
  const [page, setPage] = useState(0);
  const [never, setNever] = useState(false);
  const p = PAGES[page];
  const last = page === PAGES.length - 1;
  const close = () => {
    if (never) {
      try {
        localStorage.setItem(KEY, '1');
      } catch {
        /* 저장 못 해도 이번엔 닫힌다 */
      }
    }
    setPage(0);
    onClose();
  };
  return (
    <Dialog isOpen={isOpen} onOpenChange={(open) => !open && close()} width={360} padding={6}>
      <VStack gap={4} hAlign="center">
        <Slime key={p.mood} size={112} mood={p.mood} live label={`피니: ${p.title}`} />
        <VStack gap={2} hAlign="center">
          <Text type="large" weight="semibold" as="h2">
            {p.title}
          </Text>
          <Text color="secondary" justify="center" textWrap="pretty">
            {p.text}
          </Text>
        </VStack>
        <Text color="secondary" aria-label={`${PAGES.length}장 중 ${page + 1}장`}>
          {PAGES.map((_, i) => (i === page ? '●' : '○')).join(' ')}
        </Text>
        <HStack gap={2} hAlign="between" vAlign="center" width="100%" wrap="wrap" className="guide-actions">
          <CheckboxInput label="다시 보지 않기" value={never} onChange={setNever} />
          <HStack gap={2}>
            {page > 0 ? <Button variant="ghost" label="이전" clickAction={() => setPage(page - 1)} /> : null}
            {last ? null : <Button variant="ghost" label="건너뛰기" clickAction={close} />}
            <Button variant="primary" label={last ? '시작하기' : '다음'} clickAction={() => (last ? close() : setPage(page + 1))} />
          </HStack>
        </HStack>
      </VStack>
    </Dialog>
  );
}
