/** Tooltips on where a word of the translation comes from, for words the
 *  surveyed vocabulary (term_surveys) does not cover. The tooltip explains the
 *  word itself rather than its sense in one verse. */
export interface TranslationTerm {
  words: string[];
  arabic: string;
  transliteration: string;
  /** Verse references ("35:1") are linked. */
  note: string;
  /** '' when the word has no Arabic root (a loanword), so no root page. */
  rootBuckwalter: string;
}

/** Plain English words. Matched as whole words, so list only words the
 *  translation uses for this one Arabic word. */
export const TRANSLATION_TERMS: TranslationTerm[] = [
  {
    // "angel(s)" stands for malak in all 86 verses that have the word, and nowhere else.
    words: ['angel', 'angels'],
    arabic: 'مَلَك، مَلَائِكَة',
    transliteration: 'malak, plural malāʾikah',
    note:
      'Most classical dictionaries trace malak to alūk, a message carried for someone: an angel is first of all an envoy. ' +
      'The Qur’an shows the same. God makes the angels envoys (35:1) and sends them down with His command (16:2). ' +
      'They are entrusted with tasks, as one is with death (32:11), and do what they are commanded (66:6). ' +
      'The power they carry is not their own: even their intercession avails nothing until God permits it (53:26).',
    rootBuckwalter: 'mlk',
  },
];

/** Words the translation keeps in Arabic (*dīn*). Found by their italic marks,
 *  so a term here never touches plain English text. */
export const KEPT_TERMS: TranslationTerm[] = [
  {
    words: ['dīn'],
    arabic: 'دِين',
    transliteration: 'dīn',
    note:
      'The binding way a person holds to and answers for. In pre-Islamic poetry it is also the code a people is bound by. The Qur’an uses it for the way God prescribes (42:13), for the obedience owed to Him alone (39:2–3), and for the Day of Judgment (1:4). “Religion” would be too narrow, so the word is kept.',
    rootBuckwalter: 'dyn',
  },
  {
    words: ['ḥanīf', 'ḥunafāʾ'],
    arabic: 'حَنِيف، حُنَفَاء',
    transliteration: 'ḥanīf, plural ḥunafāʾ',
    note:
      'The root is leaning. The ḥanīf leans away from what others worship and toward God alone. The Qur’an explains the word by contrast: Abraham was a ḥanīf, and “not one of those who set up partners” (6:79, 6:161).',
    rootBuckwalter: 'Hnf',
  },
  {
    words: ['ribā'],
    arabic: 'رِبَوٰا',
    transliteration: 'ribā',
    note:
      'The root is growing and rising. Ribā is the increase taken on what others owe, “doubled and doubled again” (3:130). The Qur’an sets it against giving in charity (2:276, 30:39).',
    rootBuckwalter: 'rbw',
  },
  {
    words: ['ummī', 'ummiyyūn'],
    arabic: 'أُمِّيّ، أُمِّيُّون',
    transliteration: 'ummī, plural ummiyyūn',
    note:
      'The Qur’an uses the word beside “those who were given the Book” (3:20), and of people who do not know the Book (2:78). So the ummī is someone from a people who had no scripture before.',
    rootBuckwalter: 'Amm',
  },
  {
    words: ['fūm'],
    arabic: 'فُوم',
    transliteration: 'fūm',
    note:
      'Something the earth grows. The word comes only here (2:61). In pre-Islamic poetry it is a grain crop; some have read it as garlic.',
    rootBuckwalter: 'fwm',
  },
  {
    words: ['rāʿinā'],
    arabic: 'رَٰعِنَا',
    transliteration: 'rāʿinā',
    note:
      '“Attend to us.” The root is watching over, as a herdsman watches a flock. The Qur’an says some twisted this word with their tongues to insult the Messenger (4:46), so those who trust are told to use another.',
    rootBuckwalter: 'rEy',
  },
  {
    words: ['unẓurnā'],
    arabic: 'ٱنظُرْنَا',
    transliteration: 'unẓurnā',
    note:
      '“Look toward us.” It asks for the same thing as rāʿinā, in a word that could not be twisted into an insult (2:104, 4:46).',
    rootBuckwalter: 'nZr',
  },
  {
    words: ['imām'],
    arabic: 'إِمَام',
    transliteration: 'imām',
    note:
      'What goes in front and is followed. It can be a person who leads (2:124), a Book (11:17), or a record in which everything is counted (36:12).',
    rootBuckwalter: 'Amm',
  },
  {
    words: ['qiṣāṣ'],
    arabic: 'قِصَاص',
    transliteration: 'qiṣāṣ',
    note:
      'The root is following a track step by step. Qiṣāṣ follows the deed exactly: like for like, and no more. The same verses open a way to pardon (2:178).',
    rootBuckwalter: 'qSS',
  },
  {
    words: ['sakīnah'],
    arabic: 'سَكِينَة',
    transliteration: 'sakīnah',
    note:
      'The root is stillness after movement. It is the calm God sends down into hearts, often at a time of fear (9:26, 9:40, 48:4).',
    rootBuckwalter: 'skn',
  },
  {
    words: ['kursī'],
    arabic: 'كُرْسِيّ',
    transliteration: 'kursī',
    note:
      'A seat. In 38:34 it is the seat of Solomon the king. Here it takes in the heavens and the earth, so it speaks of how far God’s rule reaches (2:255).',
    rootBuckwalter: 'krs',
  },
  {
    words: ['birr'],
    arabic: 'بِرّ',
    transliteration: 'birr',
    note:
      'Being true, in word and in deed. The Qur’an says what it is (2:177) and what it is not (2:189).',
    rootBuckwalter: 'brr',
  },
  {
    words: ['kalālah'],
    arabic: 'كَلَٰلَة',
    transliteration: 'kalālah',
    note:
      'Someone who dies and leaves neither parent nor child, so that brothers and sisters inherit. The Qur’an explains the word itself in 4:176.',
    rootBuckwalter: 'kll',
  },
  {
    words: ['junub'],
    arabic: 'جُنُب',
    transliteration: 'junub',
    note:
      'The root is the side, and distance. A person who is junub stands apart from the ṣalāh until they have washed (4:43, 5:6).',
    rootBuckwalter: 'jnb',
  },
  {
    words: ['fatīl'],
    arabic: 'فَتِيل',
    transliteration: 'fatīl',
    note:
      'The thin twisted thread in the groove of a date stone. It stands for the smallest thing there is.',
    rootBuckwalter: 'ftl',
  },
  {
    words: ['naqīr'],
    arabic: 'نَقِير',
    transliteration: 'naqīr',
    note:
      'The tiny pit on the back of a date stone, as if a beak had pecked it. It stands for next to nothing.',
    rootBuckwalter: 'nqr',
  },
  {
    words: ['qiṭmīr'],
    arabic: 'قِطْمِير',
    transliteration: 'qiṭmīr',
    note:
      'The thin skin around a date stone. It is named as the least thing anyone could own (35:13).',
    rootBuckwalter: 'qTmr',
  },
  {
    words: ['jibt'],
    arabic: 'جِبْت',
    transliteration: 'jibt',
    note:
      'The dictionaries explain it as a thing with no good in it, or as a sorcerer. The Qur’an names it once, beside the powers that exceed all bounds (ṭāghūt), as something people trust in instead of God (4:51).',
    rootBuckwalter: 'jbt',
  },
  {
    words: ['diyah'],
    arabic: 'دِيَة',
    transliteration: 'diyah',
    note:
      'What is handed over to the family of someone who was killed by mistake (4:92).',
    rootBuckwalter: 'wdy',
  },
  {
    words: ['zabūr'],
    arabic: 'زَبُور',
    transliteration: 'zabūr',
    note:
      'A written scripture. The plural, zubur, is used for the scriptures of earlier messengers (3:184, 35:25). The zabūr was given to David (4:163, 17:55).',
    rootBuckwalter: 'zbr',
  },
  {
    words: ['naṣārā'],
    arabic: 'نَصَٰرَىٰ',
    transliteration: 'naṣārā',
    note:
      'The name the Qur’an uses for Christians. It ties the name to naṣr, help: Jesus asks “Who will be my helpers toward God?” and the disciples answer, “We are the helpers of God” (3:52, 61:14).',
    rootBuckwalter: 'nSr',
  },
  {
    words: ['sharīʿah', 'shirʿah'],
    arabic: 'شَرِيعَة، شِرْعَة',
    transliteration: 'sharīʿah, shirʿah',
    note:
      'A way opened down to water, where people and animals can go and drink. In the Qur’an it is an open road that people are set on and told to follow (45:18, 5:48).',
    rootBuckwalter: '$rE',
  },
  {
    words: ['baḥīrah'],
    arabic: 'بَحِيرَة',
    transliteration: 'baḥīrah',
    note:
      'A name people gave to a kind of livestock they set apart. The root is a wide opening, and the Qur’an speaks of people slitting the ears of livestock (4:119). It says God appointed no such thing (5:103).',
    rootBuckwalter: 'bHr',
  },
  {
    words: ['sāʾibah'],
    arabic: 'سَآئِبَة',
    transliteration: 'sāʾibah',
    note:
      'A name people gave to a kind of livestock they set apart. The root is running loose, as an animal left to roam. The Qur’an says God appointed no such thing (5:103).',
    rootBuckwalter: 'syb',
  },
  {
    words: ['waṣīlah'],
    arabic: 'وَصِيلَة',
    transliteration: 'waṣīlah',
    note:
      'A name people gave to a kind of livestock they set apart. The root is joining. The Qur’an says God appointed no such thing (5:103).',
    rootBuckwalter: 'wSl',
  },
  {
    words: ['ḥām'],
    arabic: 'حَام',
    transliteration: 'ḥām',
    note:
      'A name people gave to a kind of livestock they set apart. The root is guarding from use, and the Qur’an speaks of livestock “whose backs are forbidden” (6:138). It says God appointed no such thing (5:103).',
    rootBuckwalter: 'Hmy',
  },
  {
    words: ['mukāʾ'],
    arabic: 'مُكَاء',
    transliteration: 'mukāʾ',
    note:
      'Whistling. The word comes only here (8:35).',
    rootBuckwalter: 'mkw',
  },
  {
    words: ['taṣdiyah'],
    arabic: 'تَصْدِيَة',
    transliteration: 'taṣdiyah',
    note:
      'Clapping, a sound that comes back like an echo. The word comes only here (8:35).',
    rootBuckwalter: 'Sdy',
  },
  {
    words: ['jizyah'],
    arabic: 'جِزْيَة',
    transliteration: 'jizyah',
    note:
      'The root is one thing standing in the place of another and settling what is owed. The word comes only once, for a payment made by those who had been fighting (9:29).',
    rootBuckwalter: 'jzy',
  },
  {
    words: ['darāhim'],
    arabic: 'دَرَٰهِم',
    transliteration: 'darāhim',
    note:
      'Small silver coins. The word came into Arabic from Persian. Joseph was sold for “a few” of them (12:20).',
    rootBuckwalter: 'drhm',
  },
  {
    words: ['ʿAzīz'],
    arabic: 'عَزِيز',
    transliteration: 'ʿAzīz',
    note:
      'The mighty one: the title of the man in power in Egypt. Joseph’s brothers later call Joseph by the same title (12:78, 12:88).',
    rootBuckwalter: 'Ezz',
  },
  {
    words: ['zinā'],
    arabic: 'زِنَىٰ',
    transliteration: 'zinā',
    note:
      'Sex outside what is lawful. “Adultery” would be narrower, since in English it is said only of the married.',
    rootBuckwalter: 'zny',
  },
  {
    words: ['qurʾān'],
    arabic: 'قُرْءَان',
    transliteration: 'qurʾān',
    note:
      'The act of reciting. The same word is the name of the Book. Here it is the recitation at dawn (17:78).',
    rootBuckwalter: 'qrA',
  },
  {
    words: ['rūḥ'],
    arabic: 'رُوح',
    transliteration: 'rūḥ',
    note:
      'The root holds breath and wind. God breathes of His rūḥ into the human being (15:29, 32:9), sends it down with the angels by His command (16:2, 97:4), and says that it “is by my Lord’s command” (17:85).',
    rootBuckwalter: 'rwH',
  },
  {
    words: ['firdaws'],
    arabic: 'فِرْدَوْس',
    transliteration: 'firdaws',
    note:
      'A walled garden with many trees. The word came into Arabic from other languages, and English “paradise” goes back to the same source. It comes twice (18:107, 23:11).',
    rootBuckwalter: '',
  },
  {
    words: ['ṣawm'],
    arabic: 'صَوْم',
    transliteration: 'ṣawm',
    note:
      'Holding back. Elsewhere the Qur’an uses the root for holding back from food and drink (2:187). Here it is from speech, as Mary says herself (19:26).',
    rootBuckwalter: 'Swm',
  },
  {
    words: ['dhū al-kifl'],
    arabic: 'ذُو ٱلْكِفْل',
    transliteration: 'dhū al-kifl',
    note:
      '“The one with the kifl.” A kifl is a share allotted to someone (4:85, 57:28). The Qur’an names him twice among those who endured and the best (21:85, 38:48), and tells no more about him.',
    rootBuckwalter: 'kfl',
  },
  {
    words: ['ʿifrīt'],
    arabic: 'عِفْرِيت',
    transliteration: 'ʿifrīt',
    note:
      'A strong and cunning one. The word comes only once, of one of the jinn in Solomon’s service (27:39).',
    rootBuckwalter: 'Efr',
  },
  {
    words: ['zaqqūm'],
    arabic: 'زَقُّوم',
    transliteration: 'zaqqūm',
    note:
      'A tree that grows from the root of the Blaze, and is “the food of the sinner” (37:62–66, 44:43–46, 56:52).',
    rootBuckwalter: 'zqm',
  },
  {
    words: ['mālik'],
    arabic: 'مَٰلِك',
    transliteration: 'mālik',
    note:
      'The one who has charge of something. The people in the Fire call out to him; the verse tells no more about him (43:77).',
    rootBuckwalter: 'mlk',
  },
  {
    words: ['fatḥ'],
    arabic: 'فَتْح',
    transliteration: 'fatḥ',
    note:
      'The opening of what was shut. God gives it and opens the way (48:1, 110:1).',
    rootBuckwalter: 'ftH',
  },
  {
    words: ['ẓihār'],
    arabic: 'ظِهَار',
    transliteration: 'ẓihār',
    note:
      'From ẓahr, the back. A man told his wife that she was to him like his mother’s back, and so shut her out. The Qur’an answers, “they are not your mothers” (58:2).',
    rootBuckwalter: 'Zhr',
  },
  {
    words: ['Salsabīl'],
    arabic: 'سَلْسَبِيل',
    transliteration: 'Salsabīl',
    note:
      'The name of a spring in the Garden. The word speaks of water that goes down easily. It comes only here (76:18).',
    rootBuckwalter: '',
  },
  {
    words: ['Tasnīm'],
    arabic: 'تَسْنِيم',
    transliteration: 'Tasnīm',
    note:
      'The name of a spring from which those brought near to God drink (83:27–28). The root is rising high, like the hump of a camel.',
    rootBuckwalter: 'snm',
  },
  {
    words: ['sijjīn'],
    arabic: 'سِجِّين',
    transliteration: 'sijjīn',
    note:
      'From the root of sijn, prison. The Qur’an asks what it is and answers: “a record inscribed” (83:7–9).',
    rootBuckwalter: 'sjn',
  },
  {
    words: ['ʿilliyyīn', 'ʿilliyyūn'],
    arabic: 'عِلِّيِّين، عِلِّيُّون',
    transliteration: 'ʿilliyyīn, ʿilliyyūn',
    note:
      'From the root of being high. The Qur’an asks what it is and answers: “a record inscribed, witnessed by those brought near” (83:18–21).',
    rootBuckwalter: 'Elw',
  },
  {
    words: ['ḍarīʿ'],
    arabic: 'ضَرِيع',
    transliteration: 'ḍarīʿ',
    note:
      'The dictionaries describe a dry, thorny plant. The Qur’an says that it “does not nourish or satisfy hunger” (88:6–7).',
    rootBuckwalter: 'DrE',
  },
  {
    words: ['dhikr'],
    arabic: 'ذِكْر',
    transliteration: 'dhikr',
    note:
      'Remembering, and being remembered and spoken of. God raised high the remembrance of the Messenger (94:4).',
    rootBuckwalter: '*kr',
  },
  {
    words: ['zabāniyah'],
    arabic: 'زَبَانِيَة',
    transliteration: 'zabāniyah',
    note:
      'The root is a hard shove, as when a camel kicks away the one milking her. The word comes only once, for those who thrust people into the Fire (96:18).',
    rootBuckwalter: 'zbn',
  },
  {
    words: ['qadr'],
    arabic: 'قَدْر',
    transliteration: 'qadr',
    note:
      'The measure of a thing, and setting it. On this night every wise matter is made distinct (44:4), and the angels and the Spirit come down with every matter (97:4).',
    rootBuckwalter: 'qdr',
  },
  {
    words: ['kawthar'],
    arabic: 'كَوْثَر',
    transliteration: 'kawthar',
    note:
      'From the root for “many”, in a form that makes it stronger: abundance upon abundance. The word comes only here (108:1).',
    rootBuckwalter: 'kvr',
  },
  {
    words: ['ṣamad'],
    arabic: 'صَمَد',
    transliteration: 'ṣamad',
    note:
      'The root is heading straight toward someone. Before the Qur’an, a chief was called ṣamad because people came to him with their needs. God is the One to whom all turn (112:2).',
    rootBuckwalter: 'Smd',
  },
];
