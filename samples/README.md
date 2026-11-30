# Demo clips

The kiosk's **Demo** button plays these recordings through the real pipeline
(WhisperX → NLU → dialogue), exactly as if a patient were speaking into the mic.
A scenario only shows up once all of its clips exist.

Record each line as a short clip (any format ffmpeg reads: `.webm`, `.m4a`, `.wav`, `.mp3`; if you
use another extension, update `manifest.json`). Speak naturally, one answer per clip, at a normal
distance from the mic. Real voices only: the clips are part of the demo of speech recognition.

## hindi_one_shot
| file | say |
|---|---|
| hi_1_oneshot.webm | मेरा नाम रमेश कुमार है, पैंतालीस साल, तीन दिन से बुखार है |
| hi_2_gender.webm | पुरुष |
| hi_3_phone.webm | नौ आठ सात छह पांच, चार तीन दो एक शून्य |
| hi_4_village.webm | रामपुर गांव से आया हूं |
| hi_5_yes.webm | हां, सही है |

## emergency
| file | say |
|---|---|
| em_1_name.webm | मेरा नाम सुरेश है |
| em_2_chest.webm | सीने में बहुत दर्द हो रहा है, सांस नहीं आ रही |

## hinglish_correction
| file | say |
|---|---|
| hx_1_oneshot.webm | Mera naam Sunita hai, umar thirty two, do din se daant mein dard hai |
| hx_2_gender.webm | Female |
| hx_3_nophone.webm | Phone nahi hai |
| hx_4_village.webm | Sitapur |
| hx_5_correct.webm | Nahi, umar baais hai |
| hx_6_yes.webm | Haan, ab sahi hai |

## marathi
| file | say |
|---|---|
| mr_1_oneshot.webm | माझं नाव सुनीता पाटील आहे, मी चाळीस वर्षांची आहे, दोन दिवसांपासून ताप आहे |
| mr_2_gender.webm | स्त्री |
| mr_3_nophone.webm | नंबर नाही |
| mr_4_village.webm | मी नाशिकहून आले |
| mr_5_yes.webm | होय, बरोबर आहे |

Tip: the kiosk at `http://localhost:8000/?record=1` has a recorder that saves each clip with the
right file name.
