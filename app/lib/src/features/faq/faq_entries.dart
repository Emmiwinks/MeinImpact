/// One question in "Fragen und Antworten".
class FaqEntry {
  const FaqEntry(this.question, this.answer);

  final String question;
  final String answer;
}

/// Every FAQ entry, in display order. Each answer describes what the code
/// does today; change it together with the code it describes:
/// the ranker (`opportunity_relevance_ranker.dart`, `interest_config.dart`,
/// `locality_config.dart`), the hand (`hand_mix.dart`, `aktionen_tab.dart`),
/// interest learning (`interest_weights.dart`), the AI mark (`ai_mark.dart`)
/// and what goes to the server (`remote_opportunity_repository.dart`,
/// `beta_feedback.dart`, `usage.dart`).
const kFaqEntries = [
  FaqEntry(
    'Wie werden meine Aktionen sortiert?',
    'Die App gibt jeder offenen Aktion Punkte und legt dir die fünf mit den '
        'meisten Punkten auf die Hand. Punkte gibt es, wenn eine Aktion '
        'einfach und alltagsnah ist, wenn sie deine Lebenslage betrifft, wenn '
        'sie in deiner Nähe ist, wenn dich ihr Thema interessiert und wenn '
        'sie zu deinen Werten oder deinem Stadthaushalt passt.\n\n'
        'Dazu mischt die App die Ebenen: höchstens drei Karten von derselben '
        'Ebene, zum Beispiel vom Bund. Und wenn es eine gibt, die dich '
        'betrifft, ist eine Karte aus deiner Stadt oder deinem Landkreis '
        'dabei.\n\n'
        'Wie viele Menschen schon unterschrieben haben, zählt nicht.',
  ),
  FaqEntry(
    'Was bewirkt „Was zu dir gehört“?',
    'Aktionen, die eine deiner Lebenslagen betreffen, rücken nach oben. '
        'Seltene Lebenslagen zählen mehr: Eine '
        'Lebenslage, die nur auf wenige Aktionen passt, hebt eine Karte '
        'stärker als eine, die auf sehr viele passt.\n\n'
        'Auf der Karte steht dann, warum sie da ist. Private Angaben nennt die '
        'Karte nie, dort steht nur „Weil es zu deinen Angaben passt“.',
  ),
  FaqEntry(
    'Was bewirken meine Werte?',
    'Deine Antworten aus dem Fragebogen zählen, sobald du mindestens vier '
        'Aussagen beantwortet hast, und nur bei Aktionen, zu denen es passende '
        'Aussagen gibt.\n\n'
        'Bei einer Petition zählt die Richtung: Passt sie zu deinen Antworten, '
        'rückt sie nach oben, sonst nach unten. Bei Ratsentscheidungen und '
        'anderen Beteiligungen zählt nur, wie wichtig dir das Thema ist. Dort '
        'kannst du dafür oder dagegen sein, deshalb rückt die Karte für beide '
        'Seiten gleich nach oben.',
  ),
  FaqEntry(
    'Was bewirkt mein Stadthaushalt?',
    'Er zählt bei Aktionen, in denen es um Geld für einen Bereich geht. Hast '
        'du einem Bereich viele Taler gegeben, rückt so eine Aktion nach oben.'
        '\n\n'
        'Bei Petitionen zählt auch, ob sie dort mehr oder weniger Geld wollen. '
        'Bei Ratsentscheidungen und anderen Beteiligungen zählt nur, was dir '
        'wichtig ist.',
  ),
  FaqEntry(
    'Welche Rolle spielt mein Ort?',
    'Kennt die App deinen Wohnort, lädt sie die Aktionen aus deinem '
        'Bundesland, vom Bund und von der EU. Aktionen einer Stadt oder eines Stadtteils rutschen nach unten, '
        'je weiter sie von deinem Wohnort weg sind. Aktionen aus deinem '
        'eigenen Stadtteil rücken nach oben. Bei Bund, Land und EU spielt die '
        'Entfernung keine Rolle.',
  ),
  FaqEntry(
    'Ändert sich die Reihenfolge mit der Zeit?',
    'Ja. Die App lernt, welche Themen dich interessieren. Drehst du eine '
        'Karte um, zählt das ein wenig für ihre Themen. Schließt du eine '
        'Aktion mit „Fertig“ ab, zählt es mehr. Legst du eine Karte mit „Thema '
        'interessiert mich nicht“ weg, zählt es dagegen.\n\n'
        'Was länger her ist, verliert an Gewicht: Nach einem Monat zählt es '
        'nur noch halb. Damit sich die Karten nicht unter deinem Finger '
        'verschieben, wirkt das Gelernte erst, wenn die Hand neu gegeben '
        'wird, etwa beim nächsten Öffnen der App oder mit „Neu mischen“.\n\n'
        'Sobald die App etwas gelernt hat, ist jede fünfte Karte ein Thema, zu '
        'dem sie noch nichts über dich weiß. So siehst du nicht nur '
        'Bekanntes.',
  ),
  FaqEntry(
    'Wo sehe ich, was die App gelernt hat?',
    'Im Profil unter „Deine Themen“. Dort stehen die Themen, die deine '
        'Karten gerade nach oben bringen. Mit dem × lässt du ein Thema '
        'vergessen.',
  ),
  FaqEntry(
    'Warum sehe ich oft dieselben Karten?',
    'Karten, an denen du vorbeigewischt hast, ohne etwas mit ihnen zu tun, '
        'legt die App beim nächsten Öffnen erst einmal zur Seite. Dann kommen '
        'die nächsten. Mit „Neu mischen“ auf der letzten Karte geht das '
        'sofort. Nach 30 Tagen oder wenn du deine Angaben änderst, kommen sie '
        'wieder.\n\n'
        'Unter „Alle … ansehen“ findest du jederzeit alle offenen Aktionen und '
        'kannst jede in deine Hand holen.',
  ),
  FaqEntry(
    'Was passiert mit Karten, die ich weglege?',
    'Sie kommen nicht wieder in deine Hand. Einen Grund anzugeben ist '
        'freiwillig. Nur „Thema interessiert mich nicht“ ändert, was die App '
        'über deine Themen lernt.',
  ),
  FaqEntry(
    'Ich habe den Fragebogen übersprungen. Wie wird dann sortiert?',
    'Ohne deine Angaben hat die App nichts, wonach sie sortieren kann. Du '
        'siehst die Aktionen deshalb in zufälliger Reihenfolge, gemischt nach '
        'Ebenen. Den Fragebogen kannst du jederzeit im Profil ausfüllen.',
  ),
  FaqEntry(
    'Wird die Reihenfolge auf meinem Handy berechnet?',
    'Ja. Die App lädt die offenen Aktionen und sortiert sie auf deinem Handy. '
        'Deine Werte, deine Lebenslagen, dein Stadthaushalt und die gelernten '
        'Themen bleiben verschlüsselt auf deinem Handy. Sie gehen nicht an '
        'unseren Server.',
  ),
  FaqEntry(
    'Was schickt die App an den Server?',
    'Nur das, was für eine Funktion nötig ist:\n'
        '• Deine Postleitzahl, wenn du sie eingibst. Damit findet der Server '
        'deinen Landkreis und deine Bundestagsabgeordneten.\n'
        '• Die Nummer deines Landkreises, wenn die App Aktionen lädt.\n'
        '• Wenn du eine Aktion mit „Fertig“ abschließt: welche Aktion es war, '
        'ohne Angaben zu dir. Dann sucht „Mein Impact“ nach Neuigkeiten '
        'dazu.\n'
        '• Für einen Brief: deinen Text und die Haltung, die du gewählt hast, '
        'damit eine KI in der EU den Brief entwirft. Wir speichern beides '
        'nicht.\n'
        '• Wenn du beim Weglegen einen Grund nennst: den Grund, deine Notiz '
        'und die Punkte, mit denen die App die Karte sortiert hat.\n'
        '• Was du unter „Dein Feedback“ schreibst.\n'
        '• Zähler wie „eine Karte wurde umgedreht“, ohne Angaben zu dir oder '
        'zur Aktion.\n\n'
        'Feedback speichern wir unter einem Codenamen und löschen es nach 180 '
        'Tagen. Die App meldet sich mit einer zufälligen Nummer an, nicht mit '
        'deinem Namen.',
  ),
  FaqEntry(
    'Woran erkenne ich Texte von einer KI?',
    'Die Frage auf der Karte und die Zusammenfassung schreibt eine KI aus den '
        'offiziellen Unterlagen. Sie tragen das KI-Zeichen der EU: ein kleines '
        'Symbol am Ende des Texts.\n\n'
        'Auch die Argumente dafür und dagegen und der Satz, was eine Aktion '
        'für Menschen in deiner Lage bedeutet, kommen von der KI. Diese Texte '
        'schreibt sie einmal für alle, sie kennt dich nicht. Die App wählt '
        'auf deinem Handy aus, was zu dir passt.',
  ),
  FaqEntry(
    'Sagt mir die App, was ich denken soll?',
    'Nein. Auf der Rückseite einer Karte steht, was dafür und was dagegen '
        'spricht. Die App sortiert nur. Bei Petitionen nutzt sie dafür auch '
        'deine Werte, wie oben beschrieben. Was du tust und was in deinem '
        'Brief steht, entscheidest du.',
  ),
  FaqEntry(
    'Schickt MeinImpact meinen Brief ab?',
    'Nein. Der Brief öffnet sich in deiner eigenen Mail-App. Du prüfst ihn, '
        'unterschreibst mit deinem Namen und schickst ihn selbst ab.',
  ),
];
