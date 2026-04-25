// Main JavaScript file for Face Recognition Attendance System

$(document).ready(function () {
    // Initialize tooltips
    $('[data-toggle="tooltip"]').tooltip();

    // Auto-hide alerts after 5 seconds
    setTimeout(function () {
        $('.alert').fadeOut('slow');
    }, 5000);

    // Form validation
    $('form').on('submit', function (e) {
        if ($(this).attr('id') === 'registerForm') {
            var password = $('#password').val();
            var confirm = $('#confirm_password').val();

            if (password !== confirm) {
                e.preventDefault();
                alert('Passwords do not match!');
                return false;
            }
        }
    });

    // Check camera availability
    function checkCamera() {
        navigator.mediaDevices.getUserMedia({ video: true })
            .then(function (stream) {
                stream.getTracks().forEach(track => track.stop());
                return true;
            })
            .catch(function (error) {
                console.error('Camera error:', error);
                $('#cameraStatus').html(`
                    <div class="alert alert-warning">
                        <strong>Warning:</strong> Camera not detected. Please check your camera settings.
                    </div>
                `);
                return false;
            });
    }

    // Export data function
    window.exportData = function (format) {
        if (format === 'csv') {
            window.location.href = '/api/export_csv';
        }
    };

    // Search functionality
    window.searchTable = function (inputId, tableId) {
        var input = $('#' + inputId);
        var filter = input.val().toUpperCase();
        var table = $('#' + tableId);
        var rows = table.find('tbody tr');

        rows.each(function () {
            var text = $(this).text().toUpperCase();
            if (text.indexOf(filter) > -1) {
                $(this).show();
            } else {
                $(this).hide();
            }
        });
    };
});

// Utility Functions
function showLoading(buttonId) {
    var btn = $('#' + buttonId);
    var originalText = btn.html();
    btn.html('<span class="loading-spinner"></span> Loading...');
    btn.prop('disabled', true);

    return {
        originalText: originalText,
        restore: function () {
            btn.html(originalText);
            btn.prop('disabled', false);
        }
    };
}

function showNotification(message, type) {
    var alertClass = type === 'success' ? 'alert-success' : 'alert-danger';
    var notification = $(`
        <div class="alert ${alertClass} alert-dismissible fade show" role="alert">
            ${message}
            <button type="button" class="close" data-dismiss="alert" aria-label="Close">
                <span aria-hidden="true">&times;</span>
            </button>
        </div>
    `);

    $('#notification-area').prepend(notification);

    setTimeout(function () {
        notification.fadeOut('slow', function () {
            $(this).remove();
        });
    }, 3000);
}

function formatDate(date) {
    var d = new Date(date);
    var year = d.getFullYear();
    var month = String(d.getMonth() + 1).padStart(2, '0');
    var day = String(d.getDate()).padStart(2, '0');
    return `${year}-${month}-${day}`;
}

function formatTime(time) {
    var d = new Date(time);
    var hours = String(d.getHours()).padStart(2, '0');
    var minutes = String(d.getMinutes()).padStart(2, '0');
    var seconds = String(d.getSeconds()).padStart(2, '0');
    return `${hours}:${minutes}:${seconds}`;
}