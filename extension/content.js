const button = document.createElement('button');
button.textContent = 'Tự động đánh giá';
button.style.backgroundColor = '#007BFF';
button.style.color = 'white';
button.style.padding = '10px 20px';
button.style.border = 'none';
button.style.borderRadius = '5px';
button.style.cursor = 'pointer';
button.style.position = 'fixed';
button.style.top = '20px';
button.style.left = '50%';
button.style.transform = 'translateX(-50%)';
button.style.boxShadow = '0 4px 8px rgba(0, 0, 0, 0.1)';
button.style.transition = 'background-color 0.3s, transform 0.3s';
button.addEventListener('mouseover', () => {
    button.style.backgroundColor = '#0056b3';
    button.style.transform = 'translateX(-50%) scale(1.05)';
});
button.addEventListener('mouseout', () => {
    button.style.backgroundColor = '#007BFF';
    button.style.transform = 'translateX(-50%) scale(1)';
});
document.body.appendChild(button);
function autoEvaluate() {
    const rows = document.querySelectorAll('tr');
    rows.forEach((row) => {
        const radios = row.querySelectorAll('input[type="radio"]');
        if (radios.length > 0) {
            radios[radios.length - 1].checked = true;
            radios[radios.length - 1].click();
        }
    });
    document.querySelectorAll('label').forEach(label => {
        const text = label.textContent || label.innerText;
        if ((text.includes("1. Không ý kiến") || text.includes("Không có ý kiến góp ý")) && !text.includes("Nếu SV không điền nội dung")) {
            label.click();
        }
    })
    const buttons = document.querySelectorAll('input[type="button"], input[type="submit"]');
    buttons.forEach(button => {
    if (button.value === 'Gửi đánh giá') {
        button.click();
    }
});


    ;
}
button.addEventListener('click', autoEvaluate);