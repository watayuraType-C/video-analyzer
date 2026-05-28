# parallel-video-analyzerの機能

## 概要
大量の動画を同時に並列で解析を行えるようにしたToolです。  
Localhostの特定のPortで立ち上がっている解析部に随時HTTP Postを送ります。  
動画ごとのResponse結果をcsvファイルにまとめ、比較検討がしやすくなります。  

## 起動画面
以下の枠があります。
1. **Contents**  
解析Contentsを指定します。  
指定したContentsが起動しているPortへHTTP Requestを送信します。  
Contentsが増やせる前提です。  
- glass-bending: Port 40041
- glass-chip-detection: Port 40031
- glass-surface-arcing: Port 40051
- chamber-large-arcing: Port 40061
- chamber-small-arcing: Port 40081
- discharge-fluctuation: Port 40071  

2. **Video Path**  
動画Fileを選択した場合は、単発動画を解析します。  
Folderを選択した場合は、配下のすべての動画を解析します。


3. **Video Info Path**  
動画に関する情報をまとめたcsv fileを指定します。  
読み込めなかった場合や、指定のCollumがない場合は、直ちにErrorを表示します。

| video-name | recipe-starttime | customer | unit | camera | glow-steps | discharge-starttime | pinup-sarttime | pinup-endtime | discharge-endtime | equipment | recipe-name | recipe-version | video-id |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 20261105-abc1 | 2024-06-17 14:30:00 | AU-L6B | 1 | 1 | [[5,12],[15,20]] | 22 | 24 | 26 | 28 | eq1 | Recipe1 | v1.0 | 1 |
| 20261105-def2 | 2024-06-17 15:00:00 | INX-T6 | 2 | 2 | [[6,15]] | 26 | 38 | 45 | 48 | eq2 | Recipe2 | v1.1 | 2 |


4. **Output Path**  
解析結果を出力するfolderを指定します。  

5. **Parallelism**  
並列処理数を指定します。  
defaultは4で、1から20まで指定可能です。

6. **Random**  
指定した動画を順々に解析していく際、Randomな順番に解析を実行する場合はTrueにします。   
defaultはFalseです。  

7. **Keyword**  
任意のstring入力枠です。  
defaultは空文字です。  
VideoPath配下の動画のうち、keywordを含むもののみを解析します。  

8. **Filtering**  
recipe-starttime, customer, unit, cameraでfilteringができるます。  
customer, unit, cameraはvideo-info.csvに実際に存在する値から選択できる形にします。  
recipe-starttimeは、範囲を指定する形です。  

9. **Target Video**  
Target Videoを表示するButtonがあります。  
押下すると、video_info Path配下の動画でkeyword, Filteringで残った動画名が表示されます。  

10. **Analyze**  
大量動画解析実施Buttonです。  
押下した場合、まずは入力Checkを行い、Errorがなければ以下の処理を行います。


## 大量動画解析処理
1. **動画情報取得**  
VideoPath配下の動画Pathをすべて取得します。  
video-info.csvのvideo-name行を閲覧し、該当する動画情報を取得します。  
ない場合は、video-info.csvに動画情報がないことを記録しておきます。  
User画面では、このstepが処理中か処理完了かの進捗がわかるようにします。

2. **解析予定動画絞り込みと並べ替え**  
Filtering条件に合わせて、解析予定の動画情報だけ残します。  
Random Onの場合はRandomに並べ替えます。  
User画面では、このstepが処理中か処理完了かの進捗がわかるようにします。

3. **Request情報取得**  
指定したContentsに合わせて、HTTP Request情報を整理します。  

例
{
    "video_path": "D:/00_TestVideos/AU-L6B/20261105-abc1.mp4",
    "recipe-starttime": "2024-06-17 14:30:00",
    "customer": "AU-L6B",
    "unit": "1",
    "camera": "2",
    "analysis-range": [
        {
            "start-time": 5,
            "end-time": 12
        },
        {
            "start-time": 15,
            "end-time": 20
        }
    ]
}  
User画面では、このstepが処理中か処理完了かの進捗がわかるようにします。

4. **Contents ServerへHTTP Request送信**  
指定したContentsのServerへRequestを送信します。  
Parallelismで指定した並列処理数分同時に送信します。  
User画面では、このstepで何本の動画がHTTP Request送信済みで、  
何本の動画がHTTP Response受理済みかわかるようにします。進捗バーで表示します。  

5. **CSV保存**  
すべての動画解析が終了した場合、Responseをまとめてcsvに保存します。  
1行1動画となります。  
どのようなCollumnが必要かは、Contentsによって異なります。  
CSV Fileは指定したOutput Folder配下にYYYYMMDD-HHMMSS-{Contents名}folderを作成し、その配下にcsv fileを保存します。  

6. **Contentsごとの追加処理**  
Contentsごとに、指定の追加処理がある場合は実施します。  
例えば、解析部で保存された画像をCopyして、Output FolderにPasteします。  

## User画面上では
- 解析の進捗が表示されています。
- 解析Stop Buttonも存在し、押下された場合は解析途中でも処理を中断し、CSV保存に移ります。
- 処理終了後、YYYYMMDD-HHMMSS-{Contents名}folderが開きます。

## 開発にあたって
- AzureのGIt Repositoryで開発を進めます。
- このTool自体は自身のPCで動くものとします。
- ただし、updateのときだけはなんかうまいことできないかな
