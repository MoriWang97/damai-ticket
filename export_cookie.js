// 在Edge/Chrome浏览器登录大麦后，按F12打开开发者工具
// 在Console中粘贴执行以下代码：

(function() {
    const cookies = document.cookie.split('; ').map(c => {
        const [name, ...v] = c.split('=');
        return {
            name: name,
            value: v.join('='),
            domain: '.damai.cn',
            path: '/'
        };
    });
    
    // 复制到剪贴板
    const json = JSON.stringify(cookies, null, 2);
    navigator.clipboard.writeText(json).then(() => {
        alert('Cookie已复制到剪贴板！\n\n请粘贴到 config/cookies.json 文件中');
    }).catch(() => {
        // 如果剪贴板API不可用，显示在控制台
        console.log('=== 请复制以下内容到 config/cookies.json ===');
        console.log(json);
        alert('Cookie已打印到控制台，请手动复制');
    });
    
    console.log('Cookie数量:', cookies.length);
})();
